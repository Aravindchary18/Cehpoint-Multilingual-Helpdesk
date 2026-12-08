from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "data" / "synthetic_tickets.jsonl"

TEXT = {
    "en": {
        "billing": [
            "My payment was debited but the invoice is missing",
            "Please refund the duplicate charge on my card",
            "The card payment failed but money was taken",
            "The invoice total is incorrect",
            "I need a receipt for my latest payment",
        ],
        "technical": [
            "The app keeps showing an error when I open it",
            "The website is not loading on my computer",
            "My VPN disconnects during every session",
            "The file download fails each time",
            "The dashboard freezes after I sign in",
        ],
        "security incident": [
            "My account was hacked and I see a suspicious login",
            "Ransomware encrypted my work files",
            "Someone accessed my account without permission",
            "I found an unknown login from another location",
            "A suspicious message stole my password",
        ],
        "account": [
            "I cannot sign in to my account",
            "Please help me reset my password",
            "I am not receiving the login OTP",
            "My account is locked after too many attempts",
            "Please update the email on my profile",
        ],
        "other": [
            "I would like to share feedback about the service",
            "Can you explain your support hours",
            "Please tell me how this feature works",
            "I have a general question about your company",
            "Thank you for the helpful support last week",
        ],
    },
    "hi_native": {
        "billing": [
            "मेरे खाते से पैसे कट गए हैं लेकिन रसीद नहीं मिली",
            "मेरे कार्ड पर दो बार शुल्क लगा है, कृपया रिफंड करें",
            "भुगतान असफल हुआ फिर भी पैसे कट गए",
            "बिल में कुल राशि गलत है",
            "मेरे भुगतान की रसीद भेजें",
        ],
        "technical": [
            "ऐप खोलते समय बार बार त्रुटि दिखती है",
            "मेरे कंप्यूटर पर वेबसाइट नहीं खुल रही",
            "वीपीएन हर सत्र में डिस्कनेक्ट हो जाता है",
            "फाइल डाउनलोड हर बार विफल होती है",
            "लॉगिन के बाद डैशबोर्ड रुक जाता है",
        ],
        "security incident": [
            "मेरा अकाउंट हैक हो गया है और संदिग्ध लॉगिन दिख रहा है",
            "रैनसमवेयर ने मेरी काम की फाइलें लॉक कर दी हैं",
            "किसी ने बिना अनुमति मेरे खाते में प्रवेश किया",
            "दूसरी जगह से अनजान लॉगिन दिखाई दिया",
            "संदिग्ध संदेश ने मेरा पासवर्ड चुरा लिया",
        ],
        "account": [
            "मैं अपने अकाउंट में लॉगिन नहीं कर पा रहा हूं",
            "कृपया मेरा पासवर्ड रीसेट करने में मदद करें",
            "मुझे लॉगिन ओटीपी नहीं मिल रहा है",
            "कई कोशिशों के बाद मेरा अकाउंट लॉक हो गया",
            "मेरी प्रोफाइल का ईमेल बदल दीजिए",
        ],
        "other": [
            "मैं सेवा के बारे में प्रतिक्रिया देना चाहता हूं",
            "आपकी सहायता का समय क्या है",
            "कृपया बताएं यह सुविधा कैसे काम करती है",
            "आपकी कंपनी के बारे में मेरा एक सवाल है",
            "पिछले सप्ताह मदद करने के लिए धन्यवाद",
        ],
    },
    "hi_roman": {
        "billing": [
            "Mere account se paise kat gaye lekin receipt nahi mili",
            "Mere card par do baar charge laga hai kripya refund karein",
            "Payment fail hua phir bhi paise kat gaye",
            "Bill mein total rakam galat hai",
            "Mere payment ki receipt bhej dijiye",
        ],
        "technical": [
            "App kholte waqt baar baar error aa raha hai",
            "Mere computer par website nahi khul rahi",
            "VPN har session mein disconnect ho jata hai",
            "File download har baar fail hoti hai",
            "Login ke baad dashboard freeze ho jata hai",
        ],
        "security incident": [
            "Mera account hack ho gaya aur suspicious login dikh raha hai",
            "Ransomware ne meri kaam ki files lock kar di hain",
            "Kisi ne bina permission mere account mein access kiya",
            "Dusri jagah se unknown login dikh raha hai",
            "Suspicious message ne mera password chura liya",
        ],
        "account": [
            "Main apne account mein login nahi kar pa raha hoon",
            "Kripya mera password reset karne mein madad karein",
            "Mujhe login OTP nahi mil raha hai",
            "Bahut koshish ke baad mera account lock ho gaya",
            "Meri profile ka email badal dijiye",
        ],
        "other": [
            "Main service ke baare mein feedback dena chahta hoon",
            "Aapke support hours kya hain",
            "Kripya batayein yeh feature kaise kaam karta hai",
            "Aapki company ke baare mein mera ek sawal hai",
            "Pichhle hafte madad karne ke liye dhanyavaad",
        ],
    },
    "bn_native": {
        "billing": [
            "আমার অ্যাকাউন্ট থেকে টাকা কেটে গেছে কিন্তু রসিদ পাইনি",
            "আমার কার্ডে দুবার চার্জ হয়েছে অনুগ্রহ করে ফেরত দিন",
            "পেমেন্ট ব্যর্থ হয়েছে তবু টাকা কেটে নিয়েছে",
            "বিলের মোট টাকা ভুল দেখাচ্ছে",
            "আমার পেমেন্টের রসিদ পাঠান",
        ],
        "technical": [
            "অ্যাপ খুললেই বারবার ত্রুটি দেখাচ্ছে",
            "আমার কম্পিউটারে ওয়েবসাইট খুলছে না",
            "প্রতিটি সেশনে ভিপিএন সংযোগ বিচ্ছিন্ন হচ্ছে",
            "ফাইল ডাউনলোড প্রতিবার ব্যর্থ হচ্ছে",
            "লগইনের পরে ড্যাশবোর্ড আটকে যাচ্ছে",
        ],
        "security incident": [
            "আমার অ্যাকাউন্ট হ্যাক হয়েছে এবং সন্দেহজনক লগইন দেখছি",
            "র‍্যানসমওয়্যার আমার কাজের ফাইল লক করেছে",
            "অনুমতি ছাড়া কেউ আমার অ্যাকাউন্টে ঢুকেছে",
            "অন্য জায়গা থেকে অজানা লগইন দেখছি",
            "সন্দেহজনক বার্তা আমার পাসওয়ার্ড চুরি করেছে",
        ],
        "account": [
            "আমি আমার অ্যাকাউন্টে লগইন করতে পারছি না",
            "দয়া করে আমার পাসওয়ার্ড রিসেট করতে সাহায্য করুন",
            "আমি লগইন ওটিপি পাচ্ছি না",
            "অনেকবার চেষ্টা করার পরে অ্যাকাউন্ট লক হয়েছে",
            "আমার প্রোফাইলের ইমেল বদলে দিন",
        ],
        "other": [
            "আমি পরিষেবা সম্পর্কে মতামত জানাতে চাই",
            "আপনাদের সহায়তার সময়সূচি কী",
            "এই সুবিধাটি কীভাবে কাজ করে বলবেন",
            "আপনাদের সংস্থা সম্পর্কে আমার একটি সাধারণ প্রশ্ন আছে",
            "গত সপ্তাহে সাহায্য করার জন্য ধন্যবাদ",
        ],
    },
    "bn_roman": {
        "billing": [
            "Amar account theke taka kete geche kintu receipt paini",
            "Amar card e duibar charge hoyeche doya kore refund korun",
            "Payment fail hoyeche tobu taka kete niyeche",
            "Bill er mot taka bhul dekhachhe",
            "Amar payment er receipt pathan",
        ],
        "technical": [
            "App khullei bar bar error dekhachhe",
            "Amar computer e website khulchhe na",
            "Proti session e VPN disconnect hochhe",
            "File download protibar fail hochhe",
            "Login er por dashboard atke jacche",
        ],
        "security incident": [
            "Amar account hack hoyeche ebong suspicious login dekhchi",
            "Ransomware amar kajer file lock kore diyeche",
            "Onumoti chara keu amar account e dhukechhe",
            "Onno jayga theke unknown login dekhchi",
            "Suspicious message amar password churi koreche",
        ],
        "account": [
            "Ami amar account e login korte parchhi na",
            "Doya kore amar password reset korte help korun",
            "Ami login OTP pachchhi na",
            "Onekbar chesta korar por account lock hoyeche",
            "Amar profile er email bodle din",
        ],
        "other": [
            "Ami service niye feedback dite chai",
            "Apnader support hours ki",
            "Ei feature ta kivabe kaj kore bolben",
            "Apnader company niye amar ekta proshno ache",
            "Got soptaho help korar jonno dhonnobad",
        ],
    },
}

URGENT = {
    "en": ["Urgent, please help immediately.", "This is happening right now; please respond urgently."],
    "hi_native": ["यह बहुत जरूरी है, कृपया तुरंत मदद करें।", "कृपया अभी जवाब दें, यह आपात स्थिति है।"],
    "hi_roman": ["Yeh bahut zaroori hai, kripya turant madad karein.", "Kripya abhi jawab dein, yeh emergency hai."],
    "bn_native": ["এটি খুব জরুরি, দয়া করে এখনই সাহায্য করুন।", "দয়া করে এখনই উত্তর দিন, এটি জরুরি অবস্থা।"],
    "bn_roman": ["Eta khub joruri, doya kore ekhoni help korun.", "Doya kore ekhoni uttor din, eta emergency."],
}
NEUTRAL = {
    "en": ["When you have a chance, could you help?", "Please look into this when convenient."],
    "hi_native": ["समय मिलने पर कृपया मदद करें।", "कृपया सुविधा के अनुसार इसे देखें।"],
    "hi_roman": ["Samay mile to kripya madad karein.", "Kripya suvidha ke anusar ise dekhein."],
    "bn_native": ["সময় হলে দয়া করে সাহায্য করবেন।", "সুবিধামতো বিষয়টি দেখবেন।"],
    "bn_roman": ["Somoy hole doya kore help korben.", "Subidha moto bishoyti dekhben."],
}
SECURITY_CONTEXT = {
    "en": ["I am worried someone still has access.", "Please secure access before more data is changed."],
    "hi_native": ["मुझे डर है कि किसी के पास अभी भी पहुंच है।", "कृपया और नुकसान से पहले खाते को सुरक्षित करें।"],
    "hi_roman": ["Mujhe chinta hai ki kisi ke paas abhi bhi access hai.", "Kripya aur nuksan se pehle account ko secure karein."],
    "bn_native": ["আমার চিন্তা হচ্ছে কেউ এখনও অ্যাক্সেস পেতে পারে।", "আরও ক্ষতির আগে অ্যাকাউন্টটি সুরক্ষিত করুন।"],
    "bn_roman": ["Amar chinta hochhe keu ekhono access pete pare.", "Aro khotir age account ta secure korun."],
}


def generate() -> list[dict]:
    rows = []
    for lang in ("en", "hi", "bn"):
        for category in ("billing", "technical", "security incident", "account", "other"):
            for urgency_index, requested_urgency in enumerate(("urgent", "normal")):
                urgency = "urgent" if category == "security incident" else requested_urgency
                for mode in range(20):
                    if lang == "en":
                        key = "en"
                        script = "Latin"
                    else:
                        roman = mode % 2 == 1
                        key = f"{lang}_{'roman' if roman else 'native'}"
                        script = "Latin" if roman else ("Devanagari" if lang == "hi" else "Bengali")
                    phrase = TEXT[key][category][(mode // 2) % 5]
                    wrapper_index = (mode // 10 + urgency_index) % 2 if category == "security incident" else (mode // 10) % 2
                    wrapper = (URGENT if urgency == "urgent" else NEUTRAL)[key][wrapper_index]
                    extra = f" {SECURITY_CONTEXT[key][urgency_index]}" if category == "security incident" else ""
                    body = f"{wrapper} {phrase}.{extra}"
                    rows.append({
                        "sample_id": f"SYN-{len(rows)+1:04d}",
                        "language": lang,
                        "script": script,
                        "category": category,
                        "urgency": urgency,
                        "subject": TEXT[key][category][(mode // 2 + 1) % 5],
                        "body": body,
                    })
    return rows


def main() -> None:
    rows = generate()
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    print(f"Wrote {len(rows)} labeled synthetic tickets to {OUTPUT}")


if __name__ == "__main__":
    main()

