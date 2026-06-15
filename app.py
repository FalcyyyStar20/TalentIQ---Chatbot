from flask import Flask, request, jsonify
from flask_cors import CORS
import PyPDF2
import requests
import docx
import re
import json

app = Flask(__name__)
CORS(app)


def extract_text_from_pdf(file):
    reader = PyPDF2.PdfReader(file)
    text = ""
    for page in reader.pages:
        text += page.extract_text() or ""
    return text


def extract_text_from_docx(file):
    doc = docx.Document(file)
    text = ""
    for para in doc.paragraphs:
        text += para.text + "\n"
    return text


def ask_ollama(prompt, temperature=0.2):
    """Lower temperature = more consistent, less creative output (good for scoring)."""
    response = requests.post(
        "http://localhost:11434/api/generate",
        json={
            "model": "mistral",
            "prompt": prompt,
            "stream": False,
            "options": {
                "temperature": temperature
            }
        }
    )
    return response.json()["response"]


def clean_json(text):
    """Extract JSON from Mistral's response — it sometimes wraps in markdown."""
    # Try to find JSON inside ```json ... ``` or just { ... }
    match = re.search(r'\{.*\}', text, re.DOTALL)
    if match:
        return match.group(0)
    return text


@app.route("/upload", methods=["POST"])
def upload():
    file = request.files["resume"]
    filename = file.filename.lower()
    if filename.endswith(".pdf"):
        text = extract_text_from_pdf(file)
    elif filename.endswith(".docx"):
        text = extract_text_from_docx(file)
    else:
        return jsonify({"error": "Unsupported file type"}), 400
    return jsonify({"text": text})





@app.route("/ats", methods=["POST"])
def ats():
    data = request.json
    resume_text = data["text"]
    prompt = f"""You are a BRUTALLY STRICT senior ATS analyzer at a top tech company. You reject most resumes. Industry reality:
- Average resume: 35-55
- Decent resume: 55-70
- Good resume: 70-80
- Excellent (top 5%): 80-90
- Outstanding (top 1%): 90+

When in doubt, DEDUCT points. Be PESSIMISTIC. Never give full marks unless the resume is genuinely exceptional in that category.

Score using this EXACT rubric. Show no mercy.

1. CONTACT INFO (max 10 pts):
   - Full name clearly visible at top: 2 pts (else 0)
   - Professional email (no gibberish like coolguy123@): 2 pts
   - Phone number with country code: 2 pts
   - LinkedIn URL: 2 pts
   - GitHub/Portfolio URL: 2 pts (deduct fully if missing — non-negotiable for tech)

2. FORMATTING (max 20 pts) — DEDUCT HEAVILY if violated:
   - No tables/columns/text boxes: 8 pts (0 if ANY present — major ATS killer)
   - No images, photos, icons, graphics: 4 pts (0 if any)
   - No headers/footers with key info: 4 pts
   - Consistent dates, fonts, spacing: 4 pts (deduct for ANY inconsistency)

3. SECTION STRUCTURE (max 15 pts):
   - Dedicated "Technical Skills" section: 5 pts (must be standalone block)
   - Experience section with company + role + dates + bullets: 5 pts
   - Education section with degree + institution + dates: 3 pts
   - Professional Summary at top: 2 pts

4. SKILLS DEPTH (max 15 pts) — be picky:
   - Programming languages listed: 4 pts (4+ langs for full marks)
   - Frameworks/Libraries: 4 pts (4+ for full marks)
   - Tools (Git, Docker, CI/CD, cloud): 4 pts
   - Specificity (versions, proficiency levels): 3 pts (deduct if vague)

5. QUANTIFIED ACHIEVEMENTS (max 20 pts) — THE BIGGEST DIFFERENTIATOR:
   Count bullets containing concrete numbers (%, $, ms, users, hours saved, team size):
   - 0 quantified bullets: 0 pts
   - 1-2 bullets: 4 pts
   - 3-4 bullets: 9 pts
   - 5-7 bullets: 14 pts
   - 8+ bullets: 20 pts

6. ACTION VERBS & WRITING (max 10 pts):
   - Strong unique action verbs throughout (Architected, Spearheaded, Optimized, Reduced, Increased): 5 pts
   - Zero buzzwords/fluff ("passionate", "hardworking", "team player", "detail-oriented"): 3 pts (deduct heavily)
   - No spelling/grammar errors: 2 pts

7. LENGTH & RELEVANCE (max 10 pts):
   - Tight, focused, 1-2 pages: 4 pts (deduct if too short OR padded)
   - All content relevant to tech role: 3 pts
   - Reverse chronological order: 3 pts

ADD UP THE CATEGORY SCORES HONESTLY. If the resume has tables, no GitHub link, vague skills, and few metrics — score in the 30-50 range. Don't be generous.

Return ONLY a valid JSON object:
{{
  "score": <total 0-100>,
  "role": "<detected role, e.g. 'Software Engineer'>",
  "category_scores": {{
    "contact": <0-10>,
    "formatting": <0-20>,
    "structure": <0-15>,
    "skills": <0-15>,
    "achievements": <0-20>,
    "writing": <0-10>,
    "length": <0-10>
  }},
  "keywords_found": ["actual skills found in resume"],
  "keywords_missing": ["important skills NOT found that this role needs"],
  "issues": [
    "specific issue with fix suggestion",
    "another specific issue with fix"
  ],
  "summary": "<one HONEST sentence about the resume quality>"
}}

Resume:
{resume_text}

Return ONLY the JSON object. Be strict. Be honest. No markdown, no extra text."""
    result = ask_ollama(prompt)
    cleaned = clean_json(result)
    return jsonify({"result": cleaned})


@app.route("/questions", methods=["POST"])
def questions():
    """Generate interview questions based on the resume."""
    data = request.json
    resume_text = data["text"]
    prompt = f"""You are a senior tech interviewer at a top company (FAANG-level).

Based on the resume below, generate exactly 6 interview questions tailored to this candidate's skills and experience.

Mix the types:
- 3 Technical questions (specific to their tech stack)
- 1 System Design question
- 1 Behavioural question
- 1 Situational question

Return ONLY a valid JSON array in this exact format:
[
  {{"text": "the full question here", "type": "Technical", "diff": 2}},
  {{"text": "the full question here", "type": "System Design", "diff": 3}}
]

Where diff is: 1=Easy, 2=Medium, 3=Hard.

Resume:
{resume_text}

Return ONLY the JSON array. No markdown, no explanation."""
    result = ask_ollama(prompt)
    # Extract JSON array
    match = re.search(r'\[.*\]', result, re.DOTALL)
    if match:
        return jsonify({"questions": match.group(0)})
    return jsonify({"questions": result})


@app.route("/chat", methods=["POST"])
def chat():
    data = request.json
    message = data["message"]
    resume_text = data.get("resume_text", "")

    resume_context = f"The user has uploaded a resume. Here it is for context:\n{resume_text}\n" if resume_text.strip() else "The user has not uploaded a resume yet."

    prompt = f"""You are TalentIQ, a friendly AI assistant for HR managers and job seekers. You help with resume optimization, ATS tips, and tech interview preparation.

STYLE RULES (very important):
- Be conversational and warm, like a helpful colleague — not robotic.
- Match response length to message length. Short messages like "hi" or "hello" get SHORT friendly replies (1-2 sentences max) that ask what they need help with.
- For real questions, structure your answer clearly:
  * Use **bold** for key points
  * Use bullet points (lines starting with -) for lists
  * Add line breaks between ideas
  * Keep paragraphs SHORT (2-3 sentences max)
- Never write a wall of text. Break things up.
- Be specific and actionable, not generic.

{resume_context}

User's message: {message}

Your reply:"""
    reply = ask_ollama(prompt)
    return jsonify({"reply": reply.strip()})


if __name__ == "__main__":
    app.run(debug=True, port=5000)