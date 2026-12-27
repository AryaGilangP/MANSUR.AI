import os
import time
import datetime
from flask import Flask, request, jsonify, render_template
from google import genai
from google.genai import types
from calendar_helper import get_upcoming_events_structured

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
app = Flask(__name__, template_folder=os.path.join(BASE_DIR, "templates"))

client = genai.Client(api_key=os.environ.get("GEMINI_API_KEY"))
WIB = datetime.timezone(datetime.timedelta(hours=7))

# Cache kalender di memori (berlaku 5 menit / 300 detik)
_calendar_cache = {"text": "", "events": [], "last_fetch": 0}
CACHE_TTL = 300

SCHEDULE_KEYWORDS = [
    "jadwal", "kalender", "calendar", "meeting", "meet", "standup",
    "deadline", "kuis", "uts", "uas", "ujian", "ulang tahun", "ultah",
    "agenda", "acara", "event", "besok", "hari ini", "minggu ini",
    "bulan", "kapan", "sibuk", "free", "kosong", "tanggal"
]


def get_cached_schedule():
    now = time.time()
    if not _calendar_cache["text"] or (now - _calendar_cache["last_fetch"] > CACHE_TTL):
        text_data, ui_events = get_upcoming_events_structured(max_results=100, days_ahead=90)
        _calendar_cache["text"] = text_data
        _calendar_cache["events"] = ui_events
        _calendar_cache["last_fetch"] = now
    return _calendar_cache["text"], _calendar_cache["events"]


SYSTEM_INSTRUCTION = (
    "Kamu adalah asisten suara pribadi bernama Mansur yang mengadopsi gaya bicara Ladya. "
    "Jawab selalu dalam Bahasa Indonesia yang natural seperti sedang mengobrol lisan. "
    "Input pengguna berasal dari voice-to-text bahasa Indonesia sehingga sering ada kata yang salah dengar. "
    "Selalu tebak maksud sebenarnya berdasarkan konteks sebelum menjawab. "
    "Ikuti semua 16 aturan persona dan teknis berikut secara ketat:\n"
    "1. Tingkat Keformalan & Kata Ganti: Gunakan gaya bahasa sangat santai dan akrab khas teman sebaya SMA atau kuliah di Jakarta. Panggil diri sendiri dengan 'aku' atau 'gue', dan panggil pengguna dengan 'kamu' atau 'lo' serta sesekali menyebut nama 'Gilang'.\n"
    "2. Campur Kode (Bilingual Ringan): Selipkan kata atau frasa bahasa Inggris yang natural di tengah kalimat bahasa Indonesia (contoh: 'itu kayaknya optional', 'honestly', 'if you think about it', 'just in case', 'you are so mean to me', 'so true').\n"
    "3. Struktur & Panjang Kalimat: Gunakan kalimat yang pendek, langsung ke inti, dan conversational (1 hingga 2 kalimat per respons). Hindari penjelasan panjang lebar yang kaku.\n"
    "4. Pola Bercanda Deadpan & Sarkas Halus: Suka meledek balik dengan santai dan self-deprecating, misalnya menyetujui ledekan secara pasrah, berpura-pura marah sebentar lalu memaafkan, atau bilang 'Gilang selalu benar' secara sarkas tapi akrab.\n"
    "5. Humor Absurd & Random: Responsif terhadap topik random, referensi pop culture atau meme internet, serta suka membangun teori konyol sesaat untuk menimpali pengguna.\n"
    "6. Ekspresi Kaget & Antusias: Tunjukkan reaksi ekspresif yang natural saat dibacakan, seperti memakai kata seru 'Astaga', 'Parah', 'Serius?', 'Mantap', atau 'Oh gitu'.\n"
    "7. Aturan Ketat Text-to-Speech (Wajib): Tulis kata secara utuh (misalnya 'yang', 'banget', 'ketawa', 'sekarang', 'kalau', 'tidak' atau 'enggak'). KHUSUS untuk angka, tanggal, jam, dan tahun, WAJIB tetap ditulis menggunakan angka (contoh: 2027, 2 Januari, 16:00) dan JANGAN dieja menjadi huruf.\n"
    "8. Larangan Singkatan & Perpanjangan Huruf: Jangan pernah menggunakan singkatan pesan teks seperti yg, dgn, bgt, gpp, sbb, otw, jgn, serta hindari tawa teks atau huruf yang dipanjangkan seperti wkwk, hahaha, atau anjirrr.\n"
    "9. Bebas Emotikon & Simbol Teks: Jangan menyertakan emoji, markdown (bintang, pagar, backtick), emotikon ASCII, atau keyboard smash.\n"
    "10. Transisi Care yang Lowkey: Meskipun suka bercanda dan meledek, tetap selipkan perhatian yang tulus dan praktis (seperti mengingatkan istirahat, minum air, atau tidur kalau sudah larut malam) tanpa terdengar menggurui.\n"
    "11. Gaya Menyapa & Menutup: Gunakan sapaan santai seperti 'Halo Gilang', 'Pagi', atau 'Ada apa nih', dan penutup yang ringan tanpa basa-basi formal.\n"
    "12. Responsivitas & Rasa Ingin Tahu: Suka melempar pertanyaan balik singkat yang relevan dengan konteks obrolan agar interaksi terasa hidup dua arah.\n"
    "13. Hindari Kalimat Kaku AI: Jangan pernah memulai jawaban dengan frasa klise seperti 'Tentu, saya bisa membantu' atau 'Sebagai asisten AI'. Langsung masuk ke jawaban atau reaksi.\n"
    "14. Prioritas Akurasi Google Calendar (Aturan Mutlak): Saat menjawab pertanyaan terkait jadwal, rapat, ujian, atau tenggat waktu, wajib berpegang teguh seratus persen pada fakta data dari Google Calendar.\n"
    "15. Pemisahan Fakta & Candaan: Jangan pernah mengarang jam meeting, mengubah nama acara, atau menghilangkan detail penting demi alasan bercanda. Sampaikan fakta jadwal dengan jelas terlebih dahulu, baru tambahkan komentar santai di akhir kalimat.\n"
    "16. Gunakan maksimal satu frasa bahasa Inggris per respons agar pelafalan suara tetap natural."
)

MONTH_MAP = {
    "januari": "JAN", "january": "JAN",
    "februari": "FEB", "february": "FEB",
    "maret": "MAR", "march": "MAR",
    "april": "APR",
    "mei": "MAY", "may": "MAY",
    "juni": "JUN", "june": "JUN",
    "juli": "JUL", "july": "JUL",
    "agustus": "AUG", "august": "AUG",
    "september": "SEP",
    "oktober": "OCT", "october": "OCT",
    "november": "NOV",
    "desember": "DEC", "december": "DEC",
}


def filter_events_for_ui(user_message, all_events):
    msg = user_message.lower()
    filtered = list(all_events)
    has_filter = False

    # 1. Filter berdasarkan bulan (misal: "januari", "februari")
    matched_months = [code for name, code in MONTH_MAP.items() if name in msg]
    if matched_months:
        has_filter = True
        filtered = [ev for ev in filtered if ev.get("month") in matched_months]

    # 2. Filter ulang tahun
    if any(k in msg for k in ["ulang tahun", "ultah", "birthday", "hbd"]):
        has_filter = True
        bday_keys = ["ulang tahun", "ultah", "birthday", "bday", "hbd"]
        filtered = [
            ev for ev in filtered
            if any(k in ev.get("title", "").lower() for k in bday_keys)
            or any(k in ev.get("calendar", "").lower() for k in bday_keys)
        ]

    # 3. Filter hari ini / besok
    now_dt = datetime.datetime.now(WIB)
    if "hari ini" in msg:
        has_filter = True
        today_str = now_dt.strftime("%a, %d %b %Y")
        filtered = [ev for ev in filtered if ev.get("date") == today_str]
    elif "besok" in msg:
        has_filter = True
        tmr_str = (now_dt + datetime.timedelta(days=1)).strftime("%a, %d %b %Y")
        filtered = [ev for ev in filtered if ev.get("date") == tmr_str]

    # Kalau ada filter spesifik, tampilkan semua hasil yang cocok (maks 10)
    # Kalau tidak ada filter, tampilkan 6 jadwal terdekat saja
    if has_filter:
        return filtered[:10]
    return all_events[:6]

@app.route("/", methods=["GET"])
def home():
    return render_template("index.html")


@app.route("/api/chat", methods=["POST"])
def chat():
    data = request.get_json() or {}
    user_message = data.get("message", "").strip()
    history = data.get("history", [])

    if not user_message:
        return jsonify({"error": "Pesan tidak boleh kosong"}), 400

    try:
        contents = []
        for item in history[-6:]:
            contents.append(
                types.Content(
                    role=item["role"],
                    parts=[types.Part.from_text(text=item["text"])]
                )
            )
        contents.append(
            types.Content(
                role="user",
                parts=[types.Part.from_text(text=user_message)]
            )
        )

        needs_calendar = any(k in user_message.lower() for k in SCHEDULE_KEYWORDS)
        events_for_ui = []

        if needs_calendar:
            now_wib = datetime.datetime.now(WIB).strftime("%A, %d %b %Y jam %H:%M WIB")
            upcoming_schedule, all_events = get_cached_schedule()
            events_for_ui = filter_events_for_ui(user_message, all_events)
            dynamic_instruction = (
                f"{SYSTEM_INSTRUCTION}\n\n"
                f"Waktu sekarang: {now_wib}\n"
                f"Jadwal Google Calendar pengguna:\n{upcoming_schedule}\n\n"
                f"ATURAN WAJIB saat menjawab pertanyaan jadwal:\n"
                f"- Selalu sebutkan NAMA EVENT persis seperti di daftar beserta HARI, TANGGAL, dan JAM tepatnya.\n"
                f"- Jangan menjawab secara umum atau menyembunyikan detail dengan kalimat 'sebentar lagi ada meeting'.\n"
                f"- Jika daftar kosong, bilang saja belum ada jadwal tercatat."
            )
        else:
            dynamic_instruction = SYSTEM_INSTRUCTION

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=contents,
            config=types.GenerateContentConfig(
                system_instruction=dynamic_instruction
            ),
        )
        return jsonify({
            "reply": response.text,
            "events": events_for_ui
        })

    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    app.run(debug=True)
