import os
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    pass
import glob
import requests
import chromadb
from tqdm import tqdm
from langchain_text_splitters import RecursiveCharacterTextSplitter

# 1. Beállítások
MD_DIR = os.getenv("JOG_MD_DIR", "./jogszabalyok/md")
COLLECTION_NAME = "jogszabalyi_tudasbazis"
OLLAMA_URL = os.getenv("OLLAMA_EMBED_BATCH_URL", "http://localhost:11434/api/embed")
MODEL_NAME = "bge-m3"
BATCH_SIZE = 50

if not os.path.exists(MD_DIR):
    print(f"Hiba: A mappa nem létezik: {MD_DIR}")
    exit(1)

md_files = glob.glob(os.path.join(MD_DIR, "**/*.md"), recursive=True)
print(f"Megtalált Markdown fájlok száma: {len(md_files)}")
if not md_files:
    print("Nem található .md fájl a mappában!")
    exit(1)

# 2. Szövegszeletelés jogszabályi szakaszokhoz igazítva
splitter = RecursiveCharacterTextSplitter(
    chunk_size=1200,
    chunk_overlap=200,
    separators=["\n# ", "\n## ", "\n### ", "\n#### ", "\n\n", "\n", " "]
)

documents = []
metadatas = []
ids = []

print("Dokumentumok beolvasása és darabolása...")
doc_idx = 0
for file_path in md_files:
    file_name = os.path.basename(file_path)
    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()
    
    chunks = splitter.split_text(content)
    for chunk in chunks:
        doc_idx += 1
        documents.append(chunk)
        metadatas.append({"source": file_name})
        ids.append(f"jog_{doc_idx}")

total_chunks = len(documents)
print(f"Összesen előállított szelet: {total_chunks}")

# 3. Chroma és Ollama kapcsolat
CHROMA_HOST = os.getenv("CHROMA_HOST", "localhost")
CHROMA_PORT = int(os.getenv("CHROMA_PORT", "8000"))
chroma_client = chromadb.HttpClient(host=CHROMA_HOST, port=CHROMA_PORT)
chroma_client.heartbeat()

collection = chroma_client.get_or_create_collection(name=COLLECTION_NAME)

# Docker bridge IP fallback eltávolítva (.env alapú beállítás)

# 4. Vektorizálás és betöltés
print("Vektorizálás indítása a GPU-n...")
for i in tqdm(range(0, total_chunks, BATCH_SIZE), desc="Haladás"):
    b_ids = ids[i:i + BATCH_SIZE]
    b_docs = documents[i:i + BATCH_SIZE]
    b_meta = metadatas[i:i + BATCH_SIZE]

    resp = requests.post(OLLAMA_URL, json={"model": MODEL_NAME, "input": b_docs}, timeout=120)
    resp.raise_for_status()
    embeddings = resp.json()["embeddings"]

    collection.upsert(
        ids=b_ids,
        documents=b_docs,
        metadatas=b_meta,
        embeddings=embeddings
    )

print(f"\n✅ Sikeresen feltöltve {total_chunks} szelet a '{COLLECTION_NAME}' gyűjteménybe!")
