import os
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
import sqlite3
import subprocess
import requests
import chromadb
from tqdm import tqdm

# 1. Adatbázis ellenőrzése és beolvasása
db_path = '/tmp/database.sqlite'
if not os.path.exists(db_path):
    print("Adatbázis kimásolása a Flowise konténerből...")
    subprocess.run(["docker", "cp", "flowise:/root/.flowise/database.sqlite", db_path], check=True)

print("Chunkok beolvasása a Flowise adatbázisból...")
conn = sqlite3.connect(db_path)
cur = conn.cursor()
cur.execute("SELECT id, pageContent FROM document_store_file_chunk ORDER BY id ASC")
rows = cur.fetchall()
conn.close()

total_chunks = len(rows)
print(f"Összesen feldolgozandó szelet: {total_chunks}")
if total_chunks == 0:
    print("Hiba: Nem található feldolgozható szövegszelet az adatbázisban.")
    exit(1)

# 2. Chroma és Ollama hálózati elérhetőség
CHROMA_HOST = os.getenv("CHROMA_HOST", "localhost")
CHROMA_PORT = int(os.getenv("CHROMA_PORT", "8000"))
chroma_client = chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
chroma_client.heartbeat()

collection = chroma_client.get_or_create_collection(name="szakmai_modszertanok")

ollama_url = os.getenv("OLLAMA_EMBED_BATCH_URL", "http://localhost:11434/api/embed")
# Docker bridge IP fallback eltávolítva (.env alapú beállítás)

print(f"Chroma kapcsolat OK. Ollama végpont: {ollama_url}")

MODEL_NAME = "bge-m3"
BATCH_SIZE = 50

# 3. Kötegelt vektorizálás és betöltés
print("Vektorizálás és betöltés indítása...")
for i in tqdm(range(0, total_chunks, BATCH_SIZE), desc="Haladás"):
    batch = rows[i:i + BATCH_SIZE]
    batch_ids = [str(r[0]) for r in batch]
    batch_texts = [r[1] for r in batch]

    resp = requests.post(ollama_url, json={"model": MODEL_NAME, "input": batch_texts}, timeout=120)
    resp.raise_for_status()
    embeddings = resp.json()["embeddings"]

    collection.upsert(
        ids=batch_ids,
        documents=batch_texts,
        embeddings=embeddings
    )

print("\n✅ Sikeresen betöltve az összes vektor a Chromába!")
