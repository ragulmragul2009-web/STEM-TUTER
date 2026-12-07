# STEM — AI Medical Tutor & Desktop Pet (BDS / BPT / MBBS)

**STEM** (`ஸ்டெம்`) is your human-like, emotionally intelligent AI Medical Tutor & Floating Desktop Pet specialized in **BDS (Dental)**, **BPT (Physiotherapy)**, and **MBBS (Medicine & Surgery)**.

## Features
- **Floating Desktop Pet**: Always stays gently on your screen like a companion pet. Click her to open the full Tutor Studio, or drag her anywhere.
- **Voice Wake & Dismiss**:
  - Say **"Stem"** / **"ஸ்டெம்"** (or press `Ctrl+Shift+S`) to summon & open STEM.
  - Say **"Stem nee po"** / **"ஸ்டெம் நீ போ"** to dismiss/hide her.
- **Natural Human Female Voice**: Powered by `gemini-3.8-flash-tts` (with `Sulafat`, `Aoede`, `Achernar`, `Leda`, `Kore` female voices) + `edge-tts` Tamil/Indian English female fallback (`ta-IN-PallaviNeural`, `en-IN-NeerjaNeural`).
- **Multilingual**: Speaks and teaches in **Tanglish (தமிழ் + English)**, **Tamil (தமிழ்)**, **English**, and more.
- **Multimodal Inputs**: Voice, Text, Photos/X-rays/OPGs/Slides, Audio notes, and PDF Textbooks.
- **Emotional Personality & Control**: Friendly, empathetic, supportive, and playfully strict (`கோவம்`) when you slack off — with emotional balance so studying never feels stressful.
- **Connected Study Tools**:
  - Interactive **Quiz & MCQ Arena**
  - **Important Exam Questions** (10-mark essays, 5-mark short notes, 2-mark answers, Viva & Mnemonics)
  - **Book & PDF Summarizer**
  - **Visual Concept Diagrams** (Mermaid flowcharts/mindmaps) & **AI Anatomical Image Generator** (`gemini-nano-banana-2.1`)
  - **Live Medical Web Search** (Google Search grounding + DuckDuckGo + Wikipedia)

## Quick Start
1. Set your Gemini API key either in `.env` (`GEMINI_API_KEY=...`) or inside the **⚙️ Settings** modal inside STEM.
2. Launch Desktop Pet + Tutor Studio:
   ```powershell
   python app.py
   ```
   Or double-click `run_stem.bat`.
3. To run in your web browser instead:
   ```powershell
   python app.py --browser
   ```
