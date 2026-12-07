import sqlite3
from datetime import date
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score, precision_score, recall_score, f1_score

DB_NAME = "club_sportiv.db"


def get_connection():
    conn = sqlite3.connect(DB_NAME)
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def populate_synthetic_history_if_needed(conn):
    """Genereaza date sintetice suplimentare daca BD are prea putini membri pentru antrenare ML."""
    cur = conn.cursor()
    nr_membri = cur.execute("SELECT COUNT(*) FROM Membri").fetchone()[0]
    if nr_membri >= 40:
        return

    rng = np.random.default_rng(42)
    ant_ids = [r[0] for r in cur.execute("SELECT id_antrenament FROM Antrenamente").fetchall()]
    antr_ids = [r[0] for r in cur.execute("SELECT id_antrenor FROM Antrenori").fetchall()]
    if not ant_ids or not antr_ids:
        return

    for i in range(nr_membri + 1, 61):
        ab = int(rng.choice([1, 2, 3], p=[0.45, 0.35, 0.20]))
        n_prez = int(rng.integers(0, 15))
        n_plati = int(rng.integers(1, 7))
        nota = int(rng.integers(1, 6))
        churn_prob = 0.85 if (n_prez <= 4 and nota <= 3) else (0.15 if n_prez >= 9 else 0.45)
        activ = 0 if rng.random() < churn_prob else 1

        cur.execute(
            "INSERT INTO Membri (nume, prenume, data_nasterii, id_abonament, activ) VALUES (?, ?, ?, ?, ?)",
            (f"Sportiv{i}", f"Test{i}", "2000-06-15", ab, activ),
        )
        m_id = cur.lastrowid
        pret = {1: 150.0, 2: 350.0, 3: 600.0}[ab]
        for _ in range(n_plati):
            cur.execute(
                "INSERT INTO Plati (id_membru, suma, data_platii, metoda_plata) VALUES (?, ?, '2026-11-01', 'Card')",
                (m_id, pret),
            )
        for k in range(min(n_prez, len(ant_ids))):
            cur.execute(
                "INSERT OR IGNORE INTO Prezente (id_membru, id_antrenament) VALUES (?, ?)",
                (m_id, ant_ids[k % len(ant_ids)]),
            )
        cur.execute(
            "INSERT INTO Evaluari_Antrenori (id_membru, id_antrenor, nota, comentariu) VALUES (?, ?, ?, ?)",
            (m_id, antr_ids[0], nota, "Evaluare generata pentru ML"),
        )
    conn.commit()


def run_ml_pipeline():
    with get_connection() as conn:
        populate_synthetic_history_if_needed(conn)

        # 1. Extragere date din BD prin interogare SQL cu JOIN si agregari
        query = """
        SELECT m.id_membru,
               a.pret AS pret_abonament,
               a.valabilitate_luni,
               COUNT(DISTINCT p.id_plata) AS nr_plati,
               COALESCE(SUM(p.suma), 0) AS total_achitat,
               (SELECT COUNT(*) FROM Prezente pr WHERE pr.id_membru = m.id_membru) AS nr_prezente,
               COALESCE((SELECT AVG(e.nota) FROM Evaluari_Antrenori e WHERE e.id_membru = m.id_membru), 3.0) AS medie_evaluari,
               (1 - m.activ) AS abandon
        FROM Membri m
        JOIN Abonamente a ON m.id_abonament = a.id_abonament
        LEFT JOIN Plati p ON m.id_membru = p.id_membru
        GROUP BY m.id_membru
        """
        df = pd.read_sql_query(query, conn)

        # 2. Curatare si pregatire set de date
        df = df.fillna(0)
        features = [
            "pret_abonament",
            "valabilitate_luni",
            "nr_plati",
            "total_achitat",
            "nr_prezente",
            "medie_evaluari",
        ]
        X = df[features]
        y = df["abandon"]

        # 3. Antrenare model simplu de clasificare (Random Forest)
        X_train, X_test, y_train, y_test = train_test_split(
            X, y, test_size=0.25, random_state=42, stratify=y
        )
        model = RandomForestClassifier(n_estimators=100, max_depth=4, random_state=42)
        model.fit(X_train, y_train)

        # 4. Evaluare metrici
        y_pred = model.predict(X_test)
        acc = accuracy_score(y_test, y_pred)
        prec = precision_score(y_test, y_pred, zero_division=0)
        rec = recall_score(y_test, y_pred, zero_division=0)
        f1 = f1_score(y_test, y_pred, zero_division=0)

        print("=== REZULTATE MODEL ML (CHURN PREDICTION) ===")
        print(f"Acuratete (Accuracy): {acc:.2%}")
        print(f"Precizie (Precision): {prec:.2%}")
        print(f"Recall:               {rec:.2%}")
        print(f"Scor F1:              {f1:.2%}")

        # 5. Salvare predictii in tabelul Churn_Predictions din BD
        probs = model.predict_proba(X)[:, 1]
        conn.execute("DELETE FROM Churn_Predictions")
        azi = str(date.today())
        for idx, row in df.iterrows():
            scor = float(round(probs[idx], 4))
            if scor >= 0.65:
                cat = "Ridicat"
            elif scor >= 0.35:
                cat = "Mediu"
            else:
                cat = "Scazut"
            conn.execute(
                """
                INSERT INTO Churn_Predictions (id_membru, scor_risc, categorie_risc, data_evaluare)
                VALUES (?, ?, ?, ?)
                """,
                (int(row["id_membru"]), scor, cat, azi),
            )
        conn.commit()
        print(f"Au fost salvate {len(df)} predictii in tabelul Churn_Predictions.")


if __name__ == "__main__":
    run_ml_pipeline()
