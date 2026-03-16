import base64, io, requests, os, json
import time

from flask import jsonify
from PIL import Image, ImageOps
from jinja2 import Template

RESPONSE_SCHEMA = {
    "type": "object",
    "properties": {
        "trust_score": {"type": "integer"},
        "location_match": {"type": "boolean"}, # האם התמונה אכן צולמה שם?
        "analysis": {"type": "string"},
        "inconsistencies": {"type": "string"},
        "verdict": {"type": "string"}
    },
    "required": ["trust_score", "location_match", "analysis", "inconsistencies", "verdict"]
}

SUMMARY_SCHEMA = {
    "type": "object",
    "properties": {
        "trust_score": {"type": "integer"},
        "analysis": {"type": "string"},
        "inconsistencies": {"type": "string"},
        "verdict": {"type": "string"}
    },
    "required": ["trust_score", "analysis", "inconsistencies", "verdict"]
}

def process_encode_image(pil_img):
    try:
        img = ImageOps.exif_transpose(pil_img)
        if img.mode in ("RGBA", "P"):
            img = img.convert("RGB")
        img = ImageOps.autocontrast(img)
        img.thumbnail((1024, 1024), Image.Resampling.LANCZOS)

        buffer = io.BytesIO()
        img.save(buffer, format="JPEG", quality=85)
        return base64.b64encode(buffer.getvalue()).decode('utf-8')
    except Exception as e:
        print(f"Error processing: {e}")
        return None


def call_server(prompt_parts, URL,schema=RESPONSE_SCHEMA):
    payload = {
        "contents": [{"parts": prompt_parts}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "responseJsonSchema": schema,
            "temperature": 0.2
        }
    }
    try:
        response = requests.post(URL, json=payload, timeout=90)

        if response.status_code != 200:
            print(f"DEBUG: Error Text: {response.text}")
            return {"analysis": "שגיאת שרת גוגל", "trust_score": 0, "inconsistencies": response.text}

        result = response.json()

        if 'candidates' not in result or not result['candidates']:
            print(f"DEBUG: No candidates. Safety filter? {result.get('promptFeedback')}")
            return {"analysis": "התגובה נחסמה או ריקה", "trust_score": 0, "inconsistencies": "Safety Block"}

        candidate = result['candidates'][0]
        if 'content' in candidate and 'parts' in candidate['content']:
            raw_text = candidate['content']['parts'][0]['text']

            clean_json = raw_text.replace('```json', '').replace('```', '').strip()
            return json.loads(clean_json)

        return {"analysis": "מבנה תגובה לא צפוי", "trust_score": 0, "inconsistencies": str(result)}

    except Exception as e:
        print(f"DEBUG: Exception in call_server: {str(e)}")
        return {"analysis": f"שגיאת קוד: {str(e)}", "trust_score": 0, "inconsistencies": "Error"}


def render_template_simple(results, summary):
    html_content = """
    <!DOCTYPE html>
    <html lang="he" dir="rtl">
    <head>
        <meta charset="UTF-8">
        <script src="https://cdn.tailwindcss.com"></script>
        <title>דו"ח ניתוח פורנזי</title>
        <link href="https://fonts.googleapis.com" rel="stylesheet">
        <style>
            body { font-family: 'Inter', system-ui, -apple-system, sans-serif; }
        </style>
    </head>
    <body class="bg-slate-100 p-4 md:p-8">
        <div class="max-w-6xl mx-auto">
            <h1 class="text-4xl font-black mb-8 text-slate-900 text-center tracking-tight">דו"ח חקירה פורנזית AI</h1>

            <!-- כרטיסיית סיכום מנהלים (Verdict) -->
            <div class="mb-12 bg-slate-900 text-white rounded-3xl shadow-2xl overflow-hidden relative border-b-8 border-blue-600">
                <div class="p-8 md:p-12 relative z-10">
                    <div class="flex items-center mb-6">
                        <span class="flex h-3 w-3 rounded-full bg-blue-500 ml-3 animate-pulse"></span>
                        <h2 class="text-sm font-black uppercase tracking-[0.2em] text-blue-400">Executive Summary & Final Verdict</h2>
                    </div>

                    <div class="grid md:grid-cols-4 gap-8 items-center">
                        <div class="md:col-span-3">
                            <p class="text-xl md:text-2xl text-slate-200 leading-relaxed font-light italic border-r-4 border-slate-700 pr-6">
                                "{{ summary.get('analysis', 'לא התקבל ניתוח סופי מהמערכת.') }}"
                            </p>
                        </div>
                        <div class="flex flex-col justify-center items-center bg-slate-800/50 rounded-2xl p-6 border border-slate-700 backdrop-blur-sm">
                            <span class="text-[10px] font-bold text-slate-500 mb-2 uppercase tracking-widest">Global Trust Score</span>
                            <div class="text-5xl font-black {% if summary.get('trust_score', 0) > 70 %}text-emerald-400{% elif summary.get('trust_score', 0) > 40 %}text-amber-400{% else %}text-red-500{% endif %}">
                                {{ summary.get('trust_score', 0) }}%
                            </div>
                        </div>
                    </div>

                    {% if summary.get('inconsistencies') %}
                    <div class="mt-8 bg-red-950/40 p-4 rounded-xl border border-red-800/50 flex items-start">
                        <span class="text-red-500 ml-3 text-xl">⚠️</span>
                        <div>
                            <h4 class="text-red-400 font-bold text-xs uppercase mb-1">Critical Risk Factors</h4>
                            <p class="text-red-200 text-sm leading-relaxed">{{ summary.get('inconsistencies') }}</p>
                        </div>
                    </div>
                    {% endif %}
                </div>
            </div>

            
            <div class="space-y-12">
                <h3 class="text-xl font-bold text-slate-800 mr-2 flex items-center">
                    <span class="w-8 h-1 bg-slate-800 ml-3"></span>
                     ({{ results|length }})
                </h3>

                {% for item in results %}
                <div class="bg-white rounded-2xl shadow-xl border border-slate-200 overflow-hidden flex flex-col lg:flex-row min-h-[400px]">

                    <!-- תצוגת התמונה -->
                    <div class="lg:w-2/5 bg-slate-950 flex items-center justify-center p-4 relative group">
                        <img src="{{ item.get('url') }}" class="rounded shadow-2xl max-h-[450px] object-contain transition-all duration-500 group-hover:scale-[1.01]" alt="Evidence">
                        <div class="absolute top-4 left-4 bg-black/50 backdrop-blur-md px-3 py-1 rounded text-[10px] text-slate-300 font-mono">
                            {{ item.get('filename') }}
                        </div>
                    </div>

                    <!-- תוכן הניתוח -->
                    <div class="p-8 lg:w-3/5 flex flex-col">
                        <div class="flex justify-between items-start mb-6">
                            <div>
                                <h2 class="text-2xl font-black text-slate-900 tracking-tight mb-1">ניתוח קובץ ראיה</h2>
                                <p class="text-slate-400 text-[10px] uppercase font-bold tracking-widest leading-none">Individual File Assessment</p>
                            </div>
                            <div class="text-right">
                                <span class="text-[10px] uppercase font-black text-slate-400 block mb-1">Confidence</span>
                                <div class="text-3xl font-black {% if item.get('trust_score', 0) > 75 %}text-emerald-500{% elif item.get('trust_score', 0) > 40 %}text-amber-500{% else %}text-red-500{% endif %}">
                                    {{ item.get('trust_score', 0) }}%
                                </div>
                            </div>
                        </div>

                        <div class="space-y-6 flex-grow">
                            <div class="bg-slate-50 p-5 rounded-2xl border border-slate-100">
                                <h4 class="text-[10px] font-black text-slate-400 uppercase mb-2">Findings:</h4>
                                <p class="text-slate-700 leading-relaxed text-sm">{{ item.get('analysis', 'אין ניתוח זמין') }}</p>
                            </div>
                            
                            {% if item.get('location_match') == True %}
                            <div class="mt-4 bg-emerald-50 p-3 rounded-lg border border-emerald-200 flex items-center">
                                <span class="text-emerald-600 ml-2">📍</span>
                                <p class="text-emerald-800 text-xs font-bold uppercase">Location Verified: Content matches GPS coordinates.</p>
                            </div>
                            {% elif item.get('location_match') == False %}
                            <div class="mt-4 bg-red-50 p-3 rounded-lg border border-red-200 flex items-center">
                                <span class="text-red-600 ml-2">⚠️</span>
                                <p class="text-red-800 text-xs font-bold uppercase">Location Mismatch: Image content does not match GPS metadata!</p>
                            </div>
                            {% endif %}


                            <div class="p-5 rounded-2xl border border-red-100 bg-red-50/30">
                                <h4 class="text-[10px] font-black text-red-600 uppercase mb-2 flex items-center">
                                    <span class="w-1.5 h-1.5 bg-red-600 rounded-full ml-2 animate-pulse"></span>
                                    Inconsistencies & Flags:
                                </h4>
                                <p class="text-red-800 italic text-sm font-medium">{{ item.get('inconsistencies', 'לא נמצאו סתירות מהותיות') }}</p>
                            </div>
                        </div>

                        <!-- Metadata Grid -->
                        <div class="mt-8 pt-6 border-t border-slate-100">
                            <h4 class="text-[10px] font-black text-slate-400 uppercase mb-3 tracking-widest">Metadata Extraction:</h4>
                            <div class="grid grid-cols-2 md:grid-cols-3 gap-3">
                                {% for key, val in item.get('metadata', {}).items() %}
                                <div class="p-2 bg-slate-50 rounded-lg border border-slate-100 text-[10px] font-mono overflow-hidden">
                                    <div class="text-blue-600 font-bold truncate mb-0.5">{{ key }}</div>
                                    <div class="text-slate-600 truncate {% if 'Adobe' in val or 'Photoshop' in val %}text-red-600 font-bold{% endif %}" title="{{ val }}">
                                        {{ val }}
                                    </div>
                                </div>
                                {% endfor %}
                            </div>
                        </div>
                    </div>
                </div>
                {% endfor %}
            </div>

            <footer class="mt-16 text-center text-slate-400 text-[10px] font-bold uppercase tracking-[0.3em] pb-12">
                &mdash; End of Forensic Intelligence Report &mdash;
            </footer>
        </div>
    </body>
    </html>
    """
    from jinja2 import Template
    return Template(html_content).render(results=results, summary=summary)


def analayze(image_data, user_key):
    # כתובת מודל מעודכנת ויציבה
    MODEL = "gemini-2.5-flash"  # גרסה יציבה
    URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent?key={user_key}"

    results_for_template = []
    accumulated_context = ""

    for img_info in image_data:
        time.sleep(3)
        img_path = os.path.join("cache", img_info['filename'])
        if not os.path.exists(img_path):
            print(f"Missing file: {img_path}")
            continue

        with Image.open(img_path) as pil_img:
            # חילוץ EXIF
            raw_exif = pil_img.getexif()
            suspicious_metadata = {}
            if raw_exif:
                tags = {305: "Software", 306: "DateTime", 36867: "DateTimeOrig", 271: "Make", 272: "Model"}
                for tag_id, name in tags.items():
                    val = raw_exif.get(tag_id)
                    if val: suspicious_metadata[name] = str(val)

            encoded = process_encode_image(pil_img)
            if not encoded: continue

            # הוספת המיקום המילולי שהתקבל מה-extractor
            actual_location = img_info.get('location', 'Unknown Location')

            prompt_text = f"""
            Role: Senior Digital Forensic Expert & Image Analyst.
Task: Analyze the provided image and its metadata for authenticity, specifically looking for editing software signatures and location plausibility.

Input Data:
- Filename: {img_info.get('filename', 'unknown')}
- Metadata: {json.dumps(img_info, indent=2)}
- Extracted Location: {actual_location}
- Detected Software: {img_info.get('software', 'None')}

Forensic Instructions:
1. **Software & Metadata Watchlist**: 
   - Check the 'Software' field for suspicious signatures like "Intel", "Image Intel", "Adobe", "Photoshop", "GIMP", or "AI". 
   - If any of these are present, it indicates the file is NOT an original camera-direct export. Flag this as a high-risk inconsistency.
2. **Geographical Plausibility**:
   - Compare the visual content to "{actual_location}". 
   - **Rule**: If the photo is an indoor shot or a close-up (e.g., a book, a person's face), do NOT penalize it for lacking landmarks. If the lighting and setting are "plausible" for a residential/office area at that time, consider it a 'Match'.
3. **Temporal Consistency**: Compare 'Date Created' vs 'Date Modified'. A gap suggests post-processing.
4. **Visual Integrity**: Search for "Deepfake" markers, unnatural edges, or "Image Intel" upscaling artifacts (unnatural sharpness).

**Refined Scoring & Software Logic**:

1. **Software Signature Analysis**:
   - If the software is "Image Intel", "Adobe", or "Windows Photo Editor": Apply a **Technical Penalty (-15 points)**. 
   - Reason: The file is no longer a "Camera-Original" (Primary Evidence), but has been processed by a computer.
   - However, if the visual content remains logically consistent and shows no signs of "Cutting/Pasting", do NOT drop the score below 70.

2. **Content Integrity**:
   - **High Trust (80-100)**: Original camera tags, no software signatures, plausible scene.
   - **Medium Trust (65-79)**: Contains "Image Intel" or "Adobe" tags, but the image shows NO visual signs of manipulation (consistent noise, natural shadows, no cloning). This is treated as a "Saved/Resized" file.
   - **Low Trust (0-30)**: Visible "Deepfake" markers, inconsistent pixelation, or a direct mismatch between the visual scene and GPS (e.g., GPS says 'Eilat' but photo shows 'Snow').

3. **Classification**:
   - In your 'analysis' field, specify if the edit is "Technical/Processing" (Low Risk) or "Structural/Content Change" (High Risk).

Response: Use the JSON schema. Set `location_match` to true if the scene is plausible/compatible.

"""
            if accumulated_context:
                prompt_text += f" Context from previous: {accumulated_context}"

            prompt_parts = [
                {"text": prompt_text},
                {"inline_data": {"mime_type": "image/jpeg", "data": encoded}}
            ]

            # קבלת הנתונים
            ai_data = call_server(prompt_parts, URL)

            # שמירה לתוצאות
            results_for_template.append({
                "url": f"/cache/{img_info['filename']}",
                "filename": img_info['filename'],
                "analysis": ai_data.get('analysis', 'ניתוח לא זמין'),
                "trust_score": ai_data.get('trust_score', 0),
                "inconsistencies": ai_data.get('inconsistencies', 'לא נמצאו'),
                "metadata": suspicious_metadata
            })

            # עדכון זיכרון
            accumulated_context += f" [{img_info['filename']}: {ai_data.get('analysis', '')[:50]}]"

    # סיכום סופי
    summary_data = {"analysis": "לא ניתן לייצר סיכום", "trust_score": 0}
    # Final Summary Logic
    if results_for_template:
        summary_prompt = [{
            "text": f"""
            אתה חוקר פורנזי בכיר. לפניך תוצאות ניתוח של מספר תמונות בתיק חקירה:
            {accumulated_context}

            משימה: ספק סיכום אינטגרטיבי בעברית.
            1. שקלל את כל הממצאים לציון מהימנות סופי (0-100).
            2. נתח האם התמונות מחזקות זו את זו או סותרות זו את זו.
            3. פרט ב'inconsistencies' כל דגל אדום שעלה מהקובץ כולו.
            4. בשדה 'verdict' כתוב שורת תחתונה חדה (למשל: "הראיות מהימנות" או "קיים חשש כבד לזיוף").
            """
        }]
        time.sleep(1)
        summary_data = call_server(summary_prompt, URL, schema=SUMMARY_SCHEMA)

    return render_template_simple(results_for_template, summary_data)
