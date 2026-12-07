import sqlite3
import hashlib
import hmac
import secrets
import getpass
import re
from datetime import datetime, date

DB_NAME = "club_sportiv.db"
PBKDF2_ITERATIONS = 150_000


def get_connection():
    """Returneaza o conexiune SQLite cu integritatea referentiala activata."""
    conn = sqlite3.connect(DB_NAME)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def hash_password(password: str, salt: bytes = None) -> tuple[str, str]:
    """Genereaza hash securizat PBKDF2-HMAC-SHA256 cu salt aleatoriu."""
    if salt is None:
        salt = secrets.token_bytes(16)
    pwd_hash = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS
    )
    return salt.hex(), pwd_hash.hex()


def verify_password(password: str, salt_hex: str, stored_hash_hex: str) -> bool:
    """Verifica parola in timp constant (protectie impotriva timing attacks)."""
    salt = bytes.fromhex(salt_hex)
    _, computed_hash = hash_password(password, salt)
    return hmac.compare_digest(computed_hash, stored_hash_hex)


def log_audit(conn, username: str, actiune: str, detalii: str):
    """Inregistreaza operatiile critice in jurnalul de audit."""
    conn.execute(
        """
        INSERT INTO Audit_Log (username, actiune, detalii, data_ora)
        VALUES (?, ?, ?, ?)
        """,
        (username, actiune, detalii, datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
    )


def validate_name(value: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-zĂÂÎȘȚăâîșț -]{2,50}", value.strip()))


def validate_date(value: str) -> bool:
    try:
        datetime.strptime(value.strip(), "%Y-%m-%d")
        return True
    except ValueError:
        return False


def input_int(prompt: str, min_val: int = None, max_val: int = None) -> int:
    while True:
        raw = input(prompt).strip()
        try:
            val = int(raw)
            if min_val is not None and val < min_val:
                print(f"Valoarea trebuie sa fie cel putin {min_val}.")
                continue
            if max_val is not None and val > max_val:
                print(f"Valoarea trebuie sa fie cel mult {max_val}.")
                continue
            return val
        except ValueError:
            print("Eroare: introduceti un numar intreg valid.")


def input_float(prompt: str, min_val: float = 0.01) -> float:
    while True:
        raw = input(prompt).strip()
        try:
            val = float(raw)
            if val < min_val:
                print(f"Valoarea trebuie sa fie cel putin {min_val}.")
                continue
            return round(val, 2)
        except ValueError:
            print("Eroare: introduceti o valoare numerica valida.")


def init_db():
    """Initializeaza schema completa (10 entitati + securitate + ML) si datele initiale."""
    with get_connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS Utilizatori (
                id_utilizator INTEGER PRIMARY KEY AUTOINCREMENT,
                username VARCHAR(50) NOT NULL UNIQUE,
                password_salt VARCHAR(64) NOT NULL,
                password_hash VARCHAR(128) NOT NULL,
                rol VARCHAR(20) NOT NULL CHECK (rol IN ('ADMIN', 'ANTRENOR', 'MEMBRU'))
            );

            CREATE TABLE IF NOT EXISTS Audit_Log (
                id_log INTEGER PRIMARY KEY AUTOINCREMENT,
                username VARCHAR(50) NOT NULL,
                actiune VARCHAR(50) NOT NULL,
                detalii TEXT,
                data_ora DATETIME NOT NULL
            );

            CREATE TABLE IF NOT EXISTS Abonamente (
                id_abonament INTEGER PRIMARY KEY AUTOINCREMENT,
                tip_abonament VARCHAR(50) NOT NULL UNIQUE,
                pret DECIMAL(10, 2) NOT NULL CHECK (pret > 0),
                valabilitate_luni INT NOT NULL CHECK (valabilitate_luni > 0)
            );

            CREATE TABLE IF NOT EXISTS Membri (
                id_membru INTEGER PRIMARY KEY AUTOINCREMENT,
                nume VARCHAR(50) NOT NULL,
                prenume VARCHAR(50) NOT NULL,
                data_nasterii DATE NOT NULL,
                id_abonament INT,
                activ INT NOT NULL DEFAULT 1 CHECK (activ IN (0, 1)),
                FOREIGN KEY (id_abonament) REFERENCES Abonamente(id_abonament)
            );

            CREATE TABLE IF NOT EXISTS Plati (
                id_plata INTEGER PRIMARY KEY AUTOINCREMENT,
                id_membru INT NOT NULL,
                suma DECIMAL(10, 2) NOT NULL CHECK (suma > 0),
                data_platii DATE NOT NULL,
                metoda_plata VARCHAR(30) NOT NULL CHECK (metoda_plata IN ('Card', 'Cash', 'Transfer')),
                FOREIGN KEY (id_membru) REFERENCES Membri(id_membru) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS Sali (
                id_sala INTEGER PRIMARY KEY AUTOINCREMENT,
                nume_sala VARCHAR(50) NOT NULL UNIQUE,
                capacitate INT NOT NULL CHECK (capacitate > 0)
            );

            CREATE TABLE IF NOT EXISTS Echipamente (
                id_echipament INTEGER PRIMARY KEY AUTOINCREMENT,
                id_sala INT NOT NULL,
                denumire VARCHAR(100) NOT NULL,
                stare VARCHAR(30) NOT NULL DEFAULT 'Functional'
                    CHECK (stare IN ('Functional', 'Defect', 'In mentenanta')),
                FOREIGN KEY (id_sala) REFERENCES Sali(id_sala) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS Categorii_Antrenamente (
                id_categorie INTEGER PRIMARY KEY AUTOINCREMENT,
                nume_categorie VARCHAR(50) NOT NULL UNIQUE
            );

            CREATE TABLE IF NOT EXISTS Antrenori (
                id_antrenor INTEGER PRIMARY KEY AUTOINCREMENT,
                nume VARCHAR(50) NOT NULL,
                prenume VARCHAR(50) NOT NULL,
                telefon VARCHAR(15)
            );

            CREATE TABLE IF NOT EXISTS Evaluari_Antrenori (
                id_evaluare INTEGER PRIMARY KEY AUTOINCREMENT,
                id_membru INT NOT NULL,
                id_antrenor INT NOT NULL,
                nota INT NOT NULL CHECK (nota BETWEEN 1 AND 5),
                comentariu TEXT,
                FOREIGN KEY (id_membru) REFERENCES Membri(id_membru) ON DELETE CASCADE,
                FOREIGN KEY (id_antrenor) REFERENCES Antrenori(id_antrenor) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS Antrenamente (
                id_antrenament INTEGER PRIMARY KEY AUTOINCREMENT,
                id_categorie INT NOT NULL,
                id_sala INT NOT NULL,
                id_antrenor INT NOT NULL,
                data_ora DATETIME NOT NULL,
                FOREIGN KEY (id_categorie) REFERENCES Categorii_Antrenamente(id_categorie),
                FOREIGN KEY (id_sala) REFERENCES Sali(id_sala),
                FOREIGN KEY (id_antrenor) REFERENCES Antrenori(id_antrenor)
            );

            CREATE TABLE IF NOT EXISTS Prezente (
                id_prezenta INTEGER PRIMARY KEY AUTOINCREMENT,
                id_membru INT NOT NULL,
                id_antrenament INT NOT NULL,
                UNIQUE (id_membru, id_antrenament),
                FOREIGN KEY (id_membru) REFERENCES Membri(id_membru) ON DELETE CASCADE,
                FOREIGN KEY (id_antrenament) REFERENCES Antrenamente(id_antrenament) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS Churn_Predictions (
                id_predictie INTEGER PRIMARY KEY AUTOINCREMENT,
                id_membru INT NOT NULL,
                scor_risc REAL NOT NULL CHECK (scor_risc BETWEEN 0.0 AND 1.0),
                categorie_risc VARCHAR(20) NOT NULL CHECK (categorie_risc IN ('Scazut', 'Mediu', 'Ridicat')),
                data_evaluare DATE NOT NULL,
                FOREIGN KEY (id_membru) REFERENCES Membri(id_membru) ON DELETE CASCADE
            );
            """
        )

        # Creare conturi demo securizate (hash + salt, fara parole in clar in BD)
        if conn.execute("SELECT COUNT(*) FROM Utilizatori").fetchone()[0] == 0:
            demo_users = [
                ("admin", "Admin#2026", "ADMIN"),
                ("antrenor", "Antrenor#2026", "ANTRENOR"),
                ("membru", "Membru#2026", "MEMBRU"),
            ]
            for uname, pwd, role in demo_users:
                salt_hex, hash_hex = hash_password(pwd)
                conn.execute(
                    "INSERT INTO Utilizatori (username, password_salt, password_hash, rol) VALUES (?, ?, ?, ?)",
                    (uname, salt_hex, hash_hex, role),
                )

        # Seed initial daca baza de date este goala
        if conn.execute("SELECT COUNT(*) FROM Abonamente").fetchone()[0] == 0:
            conn.executescript(
                """
                INSERT INTO Abonamente (tip_abonament, pret, valabilitate_luni) VALUES
                ('Standard', 150.00, 1), ('Premium', 350.00, 3), ('VIP', 600.00, 6);

                INSERT INTO Membri (nume, prenume, data_nasterii, id_abonament, activ) VALUES
                ('Ionescu', 'Mihai', '2001-05-15', 1, 1),
                ('Stan', 'Florin', '1999-11-20', 2, 1),
                ('Radu', 'Cristian', '2002-03-10', 3, 1);

                INSERT INTO Plati (id_membru, suma, data_platii, metoda_plata) VALUES
                (1, 150.00, '2026-11-01', 'Card'),
                (2, 350.00, '2026-11-02', 'Transfer'),
                (3, 600.00, '2026-11-03', 'Card');

                INSERT INTO Sali (nume_sala, capacitate) VALUES
                ('Sala Forta 1', 30), ('Sala Aerobic', 20), ('Teren Fotbal', 22);

                INSERT INTO Echipamente (id_sala, denumire, stare) VALUES
                (1, 'Banda de alergare', 'Functional'),
                (1, 'Set Gantere', 'Functional'),
                (3, 'Minge Fotbal', 'Functional');

                INSERT INTO Categorii_Antrenamente (nume_categorie) VALUES
                ('Fitness'), ('Fotbal'), ('Recuperare');

                INSERT INTO Antrenori (nume, prenume, telefon) VALUES
                ('Popescu', 'Ion', '0722123456'), ('Muresan', 'Andrei', '0733123456');

                INSERT INTO Evaluari_Antrenori (id_membru, id_antrenor, nota, comentariu) VALUES
                (1, 1, 5, 'Foarte atent la detalii!'),
                (2, 2, 4, 'Antrenament intens.');

                INSERT INTO Antrenamente (id_categorie, id_sala, id_antrenor, data_ora) VALUES
                (1, 1, 1, '2026-11-15 18:00:00'),
                (2, 3, 2, '2026-11-16 19:00:00');

                INSERT INTO Prezente (id_membru, id_antrenament) VALUES (1, 1), (2, 2), (3, 2);
                """
            )


def autentificare() -> tuple[str, str] | None:
    """Autentificare securizata cu maxim 3 incercari."""
    print("\n=== AUTENTIFICARE CLUB SPORTIV ===")
    print("Conturi demo: admin / Admin#2026 | antrenor / Antrenor#2026 | membru / Membru#2026")
    for incercare in range(1, 4):
        username = input("Utilizator: ").strip()
        try:
            password = getpass.getpass("Parola: ")
        except Exception:
            password = input("Parola: ")

        with get_connection() as conn:
            row = conn.execute(
                "SELECT username, password_salt, password_hash, rol FROM Utilizatori WHERE username = ?",
                (username,),
            ).fetchone()

            if row and verify_password(password, row["password_salt"], row["password_hash"]):
                log_audit(conn, username, "LOGIN_SUCCESS", f"Rol: {row['rol']}")
                print(f"Autentificare reusita! Bine ai venit, {row['username']} ({row['rol']}).")
                return row["username"], row["rol"]
            else:
                log_audit(conn, username or "anonim", "LOGIN_FAILED", f"Incercarea {incercare}")
                print(f"Credentiale invalide ({incercare}/3).")
    print("Prea multe incercari esuate. Aplicatia se inchide.")
    return None


def listeaza_membri():
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT m.id_membru, m.nume, m.prenume, m.data_nasterii,
                   a.tip_abonament, a.pret, m.activ
            FROM Membri m
            LEFT JOIN Abonamente a ON m.id_abonament = a.id_abonament
            ORDER BY m.id_membru
            """
        ).fetchall()
    print("\n--- LISTA MEMBRI ---")
    for r in rows:
        status = "Activ" if r["activ"] == 1 else "Inactiv"
        print(
            f"ID: {r['id_membru']} | {r['nume']} {r['prenume']} | Nascut: {r['data_nasterii']} "
            f"| Abonament: {r['tip_abonament']} ({r['pret']} RON) | Status: {status}"
        )


def cauta_membru():
    termen = input("Cauta dupa nume sau prenume: ").strip()
    if not termen:
        print("Termenul de cautare nu poate fi gol.")
        return
    pattern = f"%{termen}%"
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT m.id_membru, m.nume, m.prenume, a.tip_abonament
            FROM Membri m
            LEFT JOIN Abonamente a ON m.id_abonament = a.id_abonament
            WHERE m.nume LIKE ? OR m.prenume LIKE ?
            """,
            (pattern, pattern),
        ).fetchall()
    print(f"\n--- REZULTATE CAUTARE '{termen}' ---")
    if not rows:
        print("Niciun membru gasit.")
    for r in rows:
        print(f"ID: {r['id_membru']} | {r['nume']} {r['prenume']} | Abonament: {r['tip_abonament']}")


def adauga_membru(current_user: str):
    nume = input("Nume: ").strip()
    prenume = input("Prenume: ").strip()
    if not validate_name(nume) or not validate_name(prenume):
        print("Eroare validare: numele si prenumele trebuie sa contina doar litere (2-50 caractere).")
        return
    data_n = input("Data nasterii (YYYY-MM-DD): ").strip()
    if not validate_date(data_n):
        print("Eroare validare: format data invalid. Folositi YYYY-MM-DD.")
        return
    id_ab = input_int("ID Abonament (1=Standard, 2=Premium, 3=VIP): ", min_val=1)

    try:
        with get_connection() as conn:
            cur = conn.execute(
                "INSERT INTO Membri (nume, prenume, data_nasterii, id_abonament) VALUES (?, ?, ?, ?)",
                (nume, prenume, data_n, id_ab),
            )
            log_audit(conn, current_user, "CREATE_MEMBRU", f"ID={cur.lastrowid}, {nume} {prenume}")
            print(f"Membru adaugat cu succes (ID: {cur.lastrowid})!")
    except sqlite3.IntegrityError as e:
        print(f"Eroare de integritate BD: {e}")


def actualizeaza_abonament_membru(current_user: str):
    id_m = input_int("ID Membru de actualizat: ", min_val=1)
    id_ab = input_int("Noul ID Abonament (1=Standard, 2=Premium, 3=VIP): ", min_val=1)
    try:
        with get_connection() as conn:
            cur = conn.execute(
                "UPDATE Membri SET id_abonament = ? WHERE id_membru = ?", (id_ab, id_m)
            )
            if cur.rowcount:
                log_audit(conn, current_user, "UPDATE_ABONAMENT", f"Membru={id_m}, Abonament={id_ab}")
                print("Abonament actualizat cu succes!")
            else:
                print("Membrul nu a fost gasit.")
    except sqlite3.IntegrityError as e:
        print(f"Eroare de integritate BD: {e}")


def sterge_membru(current_user: str):
    id_m = input_int("ID Membru de sters: ", min_val=1)
    confirm = input(f"Confirmati stergerea membrului {id_m} si a istoricului asociat? (da/nu): ").strip().lower()
    if confirm != "da":
        print("Operatie anulata.")
        return
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM Membri WHERE id_membru = ?", (id_m,))
        if cur.rowcount:
            log_audit(conn, current_user, "DELETE_MEMBRU", f"ID={id_m} (CASCADE)")
            print("Membru sters cu succes (inclusiv platile si prezentele asociate).")
        else:
            print("Membrul nu a fost gasit.")


def inregistreaza_plata(current_user: str):
    id_m = input_int("ID Membru: ", min_val=1)
    suma = input_float("Suma (RON): ", min_val=1.0)
    metoda = input("Metoda plata (Card/Cash/Transfer): ").strip().capitalize()
    if metoda not in ("Card", "Cash", "Transfer"):
        print("Metoda invalida. Alegeti: Card, Cash sau Transfer.")
        return
    try:
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO Plati (id_membru, suma, data_platii, metoda_plata) VALUES (?, ?, ?, ?)",
                (id_m, suma, str(date.today()), metoda),
            )
            log_audit(conn, current_user, "CREATE_PLATA", f"Membru={id_m}, Suma={suma}, Metoda={metoda}")
            print("Plata inregistrata cu succes!")
    except sqlite3.IntegrityError as e:
        print(f"Eroare de integritate BD: {e}")


def inregistreaza_prezenta(current_user: str):
    id_m = input_int("ID Membru: ", min_val=1)
    id_a = input_int("ID Antrenament: ", min_val=1)
    try:
        with get_connection() as conn:
            cap_row = conn.execute(
                """
                SELECT s.capacitate,
                       (SELECT COUNT(*) FROM Prezente p WHERE p.id_antrenament = ant.id_antrenament) AS inscrisi
                FROM Antrenamente ant
                JOIN Sali s ON ant.id_sala = s.id_sala
                WHERE ant.id_antrenament = ?
                """,
                (id_a,),
            ).fetchone()
            if not cap_row:
                print("Antrenamentul specificat nu exista.")
                return
            if cap_row["inscrisi"] >= cap_row["capacitate"]:
                print("Sala a atins capacitatea maxima pentru acest antrenament!")
                return
            conn.execute(
                "INSERT INTO Prezente (id_membru, id_antrenament) VALUES (?, ?)", (id_m, id_a)
            )
            log_audit(conn, current_user, "CREATE_PREZENTA", f"Membru={id_m}, Antrenament={id_a}")
            print("Prezenta inregistrata cu succes!")
    except sqlite3.IntegrityError as e:
        print(f"Eroare (posibil prezenta duplicata sau ID invalid): {e}")


def adauga_evaluare(current_user: str):
    id_m = input_int("ID Membru: ", min_val=1)
    id_antr = input_int("ID Antrenor: ", min_val=1)
    nota = input_int("Nota (1-5): ", min_val=1, max_val=5)
    comentariu = input("Comentariu: ").strip()[:300]
    try:
        with get_connection() as conn:
            conn.execute(
                "INSERT INTO Evaluari_Antrenori (id_membru, id_antrenor, nota, comentariu) VALUES (?, ?, ?, ?)",
                (id_m, id_antr, nota, comentariu),
            )
            log_audit(conn, current_user, "CREATE_EVALUARE", f"Membru={id_m}, Antrenor={id_antr}, Nota={nota}")
            print("Evaluare salvata!")
    except sqlite3.IntegrityError as e:
        print(f"Eroare de integritate BD: {e}")


def afiseaza_program_antrenamente():
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT ant.id_antrenament, ant.data_ora, c.nume_categorie, s.nume_sala,
                   s.capacitate, a.nume || ' ' || a.prenume AS antrenor,
                   (SELECT COUNT(*) FROM Prezente p WHERE p.id_antrenament = ant.id_antrenament) AS participanti
            FROM Antrenamente ant
            JOIN Categorii_Antrenamente c ON ant.id_categorie = c.id_categorie
            JOIN Sali s ON ant.id_sala = s.id_sala
            JOIN Antrenori a ON ant.id_antrenor = a.id_antrenor
            ORDER BY ant.data_ora
            """
        ).fetchall()
    print("\n--- PROGRAM ANTRENAMENTE ---")
    for r in rows:
        print(
            f"ID: {r['id_antrenament']} | {r['data_ora']} | {r['nume_categorie']} | "
            f"Sala: {r['nume_sala']} ({r['participanti']}/{r['capacitate']}) | Antrenor: {r['antrenor']}"
        )


def raport_financiar_si_ml():
    with get_connection() as conn:
        total = conn.execute("SELECT COALESCE(SUM(suma), 0) AS total FROM Plati").fetchone()["total"]
        churn_rows = conn.execute(
            """
            SELECT m.nume || ' ' || m.prenume AS membru, cp.scor_risc, cp.categorie_risc, cp.data_evaluare
            FROM Churn_Predictions cp
            JOIN Membri m ON cp.id_membru = m.id_membru
            ORDER BY cp.scor_risc DESC
            LIMIT 10
            """
        ).fetchall()
    print("\n--- RAPORT FINANCIAR & PREDICTII ML ---")
    print(f"Total incasari inregistrate: {total:.2f} RON")
    if churn_rows:
        print("Top membri dupa riscul de abandon (ML):")
        for r in churn_rows:
            print(f"  - {r['membru']}: scor {r['scor_risc']:.2f} ({r['categorie_risc']}) | {r['data_evaluare']}")
    else:
        print("Nu exista inca predictii ML. Rulati scriptul app/ml_churn.py.")


def afiseaza_audit():
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT data_ora, username, actiune, detalii FROM Audit_Log ORDER BY id_log DESC LIMIT 15"
        ).fetchall()
    print("\n--- JURNAL DE AUDIT (Ultimele 15 operatii) ---")
    for r in rows:
        print(f"[{r['data_ora']}] {r['username']} -> {r['actiune']} | {r['detalii']}")


def meniu():
    init_db()
    auth = autentificare()
    if not auth:
        return
    username, rol = auth

    while True:
        print(f"\n=== GESTIUNE CLUB SPORTIV ({username} - {rol}) ===")
        print("1. Listeaza membri (READ)")
        print("2. Cauta membru dupa nume (SEARCH)")
        print("3. Vezi program antrenamente & ocupare (JOIN)")
        print("4. Adauga evaluare antrenor (CREATE)")
        if rol in ("ADMIN", "ANTRENOR"):
            print("5. Inregistreaza prezenta la antrenament (CREATE + verificare capacitate)")
        if rol == "ADMIN":
            print("6. Adauga membru nou (CREATE)")
            print("7. Actualizeaza abonament membru (UPDATE)")
            print("8. Sterge membru (DELETE CASCADE)")
            print("9. Inregistreaza plata (CREATE)")
            print("10. Raport financiar & Predictii ML")
            print("11. Vizualizeaza jurnalul de audit (SECURITY)")
        print("0. Iesire")

        opt = input("Alege o optiune: ").strip()
        if opt == "1":
            listeaza_membri()
        elif opt == "2":
            cauta_membru()
        elif opt == "3":
            afiseaza_program_antrenamente()
        elif opt == "4":
            adauga_evaluare(username)
        elif opt == "5" and rol in ("ADMIN", "ANTRENOR"):
            inregistreaza_prezenta(username)
        elif opt == "6" and rol == "ADMIN":
            adauga_membru(username)
        elif opt == "7" and rol == "ADMIN":
            actualizeaza_abonament_membru(username)
        elif opt == "8" and rol == "ADMIN":
            sterge_membru(username)
        elif opt == "9" and rol == "ADMIN":
            inregistreaza_plata(username)
        elif opt == "10" and rol == "ADMIN":
            raport_financiar_si_ml()
        elif opt == "11" and rol == "ADMIN":
            afiseaza_audit()
        elif opt == "0":
            print("La revedere!")
            break
        else:
            print("Optiune invalida sau acces neautorizat pentru rolul curent.")


if __name__ == "__main__":
    meniu()
