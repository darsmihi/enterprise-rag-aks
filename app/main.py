import os
import shutil
import tempfile
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from rag_engine import ingest_pdf, answer_question

app = FastAPI(title="Enterprise RAG Knowledge Assistant")

class QuestionRequest(BaseModel):
    question: str

@app.get("/health")
def health_check():
    return {"status": "healthy", "service": "rag-api"}

@app.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")

    temp_path = ""
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as tmp:
            shutil.copyfileobj(file.file, tmp)
            temp_path = tmp.name

        chunks_stored = ingest_pdf(temp_path, file.filename)
        return {"filename": file.filename, "chunks_indexed": chunks_stored}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)

@app.post("/ask")
def ask_assistant(req: QuestionRequest):
    if not req.question.strip():
        raise HTTPException(status_code=400, detail="Question cannot be empty.")
    try:
        return answer_question(req.question)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/", response_class=HTMLResponse)
def home_ui():
    return """
    <!DOCTYPE html>
    <html lang="en">
    <head>
        <meta charset="UTF-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1.0" />
        <title>Enterprise RAG Knowledge Assistant</title>
        <style>
            :root { --bg: #0f172a; --card: #1e293b; --border: #334155; --primary: #3b82f6; --text: #f8fafc; --muted: #94a3b8; --success: #10b981; }
            * { box-sizing: border-box; margin: 0; padding: 0; font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; }
            body { background: var(--bg); color: var(--text); min-height: 100vh; display: flex; justify-content: center; padding: 32px 16px; }
            .container { width: 100%; max-width: 760px; display: flex; flex-direction: column; gap: 20px; }
            .card { background: var(--card); border: 1px solid var(--border); border-radius: 14px; padding: 24px; }
            .header { display: flex; justify-content: space-between; align-items: center; margin-bottom: 6px; }
            .badge { font-size: 0.75rem; background: rgba(16,185,129,0.15); color: var(--success); border: 1px solid rgba(16,185,129,0.3); padding: 4px 10px; border-radius: 999px; font-weight: 600; }
            p.sub { color: var(--muted); font-size: 0.9rem; margin-bottom: 16px; }
            .row { display: flex; gap: 10px; }
            input[type="file"], input[type="text"] { flex: 1; padding: 12px; border-radius: 8px; border: 1px solid var(--border); background: #0f172a; color: var(--text); font-size: 0.95rem; }
            button { padding: 12px 20px; background: var(--primary); color: white; border: none; border-radius: 8px; font-weight: 600; cursor: pointer; }
            button:disabled { opacity: 0.5; cursor: not-allowed; }
            .status { margin-top: 10px; font-size: 0.85rem; color: var(--success); }
            .answer-box { margin-top: 16px; padding: 16px; background: #0f172a; border: 1px solid var(--border); border-radius: 10px; line-height: 1.6; white-space: pre-wrap; display: none; }
            .sources { margin-top: 10px; font-size: 0.8rem; color: var(--muted); }
        </style>
    </head>
    <body>
        <div class="container">
            <div class="card">
                <div class="header">
                    <h2>1. Ingest Knowledge Base (PDF)</h2>
                    <span class="badge">AKS + Qdrant RAG</span>
                </div>
                <p class="sub">Upload internal PDFs to chunk, generate Gemini embeddings, and store vectors in Qdrant.</p>
                <div class="row">
                    <input type="file" id="pdfInput" accept=".pdf" />
                    <button id="uploadBtn" onclick="uploadPdf()">Index PDF</button>
                </div>
                <div class="status" id="uploadStatus"></div>
            </div>

            <div class="card">
                <h2>2. Ask Enterprise Assistant</h2>
                <p class="sub" style="margin-top:6px;">Queries Qdrant for top-matching context chunks and synthesizes an answer.</p>
                <div class="row">
                    <input type="text" id="questionInput" placeholder="e.g., What is the leave policy or project timeline?" />
                    <button id="askBtn" onclick="askQuestion()">Ask AI</button>
                </div>
                <div class="answer-box" id="answerBox"></div>
                <div class="sources" id="sourcesBox"></div>
            </div>
        </div>

        <script>
            async function uploadPdf() {
                const file = document.getElementById("pdfInput").files[0];
                if (!file) return alert("Select a PDF file first.");
                const btn = document.getElementById("uploadBtn");
                const status = document.getElementById("uploadStatus");
                btn.disabled = true;
                status.textContent = "Chunking & indexing vectors into Qdrant...";
                const formData = new FormData();
                formData.append("file", file);
                try {
                    const res = await fetch("/upload", { method: "POST", body: formData });
                    const data = await res.json();
                    if (!res.ok) throw new Error(data.detail);
                    status.textContent = `Indexed "${data.filename}" (${data.chunks_indexed} vector chunks stored in Qdrant).`;
                } catch (err) {
                    status.style.color = "#ef4444";
                    status.textContent = "Error: " + err.message;
                } finally {
                    btn.disabled = false;
                }
            }

            async function askQuestion() {
                const question = document.getElementById("questionInput").value.trim();
                if (!question) return;
                const btn = document.getElementById("askBtn");
                const box = document.getElementById("answerBox");
                const src = document.getElementById("sourcesBox");
                btn.disabled = true;
                box.style.display = "block";
                box.textContent = "Searching vector database & generating answer...";
                src.textContent = "";
                try {
                    const res = await fetch("/ask", {
                        method: "POST",
                        headers: { "Content-Type": "application/json" },
                        body: JSON.stringify({ question })
                    });
                    const data = await res.json();
                    if (!res.ok) throw new Error(data.detail);
                    box.textContent = data.answer;
                    if (data.sources && data.sources.length) {
                        src.textContent = "Retrieved Sources: " + data.sources.join(", ");
                    }
                } catch (err) {
                    box.textContent = "Error: " + err.message;
                } finally {
                    btn.disabled = false;
                }
            }
        </script>
    </body>
    </html>
    """
