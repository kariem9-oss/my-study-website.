# Standalone web app: engine code is embedded below so no separate engine.py is needed.
import sys
sys.modules["engine"] = sys.modules[__name__]

import logging
import json
import os
import re
import time
import asyncio
import threading
import requests
import unicodedata
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes

# ==========================================
# ⚙️ الإعدادات الأساسية
# ==========================================
BOT_TOKEN = ""  # Telegram token intentionally removed
OWNER_ID = 1843317304
DEV_ACCOUNT_URL = "https://t.me/Mo_Kareem1"

# روابط وقنوات البوت
BOT_LINK = "http://t.me/kimo_1777_bot"
BOT_USERNAME = "@kimo_1777_bot"
DEV_CHANNEL_URL = "https://t.me/kimo_1777"
DEV_CHANNEL_USERNAME = "@Mo_Kareem1"
PROOF_CHANNEL_URL = "https://t.me/kimo_17777"
PROOF_CHANNEL_USERNAME = "@Mo_Kareem1"
WELCOME_GIF = "https://t.me/Mo_Kareem1"

TIMEOUT = 20
EFFECT_FIRE  = "5046509860389126442"
EFFECT_PARTY = "5104841245755180586"

logging.basicConfig(format="%(asctime)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

USERS = {}
DB_FILE = "users_db.json"

# ==========================================
# 💾 قاعدة البيانات
# ==========================================
def load_db():
    try:
        if os.path.exists(DB_FILE):
            with open(DB_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                d.setdefault("users", [])
                d.setdefault("success", 0)
                d.setdefault("failed", 0)
                d.setdefault("banned", {})
                d.setdefault("total_seconds", 0)
                return d
    except: pass
    return {"users": [], "success": 0, "failed": 0, "banned": {}, "total_seconds": 0}

def save_db(d):
    try:
        with open(DB_FILE, "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False, indent=2)
    except: pass

DB = load_db()

def safe_json(response):
    try: return response.json()
    except Exception: return None

def mask_id(uid):
    uid = str(uid)
    if len(uid) <= 5: return uid
    if len(uid) <= 9: return uid[:3] + "*" * (len(uid) - 5) + uid[-2:]
    return uid[:3] + "*" * (len(uid) - 7) + uid[-4:]

def fmt_duration(seconds):
    seconds = int(seconds)
    if seconds < 60: return f"{seconds} ثانية"
    m, s = divmod(seconds, 60)
    if m < 60: return f"{m} دقيقة و {s} ثانية"
    h, m = divmod(m, 60)
    return f"{h} ساعة و {m} دقيقة"

# ==========================================
# 🛡️ التحقق من الاشتراك الإجباري
# ==========================================
async def check_sub(bot, user_id):
    channels = [DEV_CHANNEL_USERNAME, PROOF_CHANNEL_USERNAME]
    for ch in channels:
        try:
            member = await bot.get_chat_member(ch, user_id)
            if member.status not in ['creator', 'administrator', 'member']:
                return False
        except Exception as e:
            logger.error(f"Sub check error for {ch}: {e}")
            pass 
    return True

async def send_sub_msg(chat_id, context):
    text = (
        "<blockquote>"
        "⚠️ <b>عذراً عزيزي،</b>\n\n"
        "للاستفادة من خدمات البوت، يجب عليك\n"
        "الاشتراك في قنواتنا أولاً.\n\n"
        f"📢 <b>قناة المطور:</b> {DEV_CHANNEL_USERNAME}\n"
        f"🛡️ <b>قناة الثقة:</b> {PROOF_CHANNEL_USERNAME}\n"
        "</blockquote>\n\n"
        "👇 <b>اضغط اشترك ثم تحقق:</b>"
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("📢 قناة المطور", url=DEV_CHANNEL_URL, style="primary")],
        [InlineKeyboardButton("🛡️ قناة الثقة", url=PROOF_CHANNEL_URL, style="primary")],
        [InlineKeyboardButton("✅ تحقق من الاشتراك", callback_data="check_sub", style="success")]
    ])
    try:
        await context.bot.send_message(chat_id, text, reply_markup=kb, parse_mode="HTML")
    except: pass

# ==========================================
# 🎯 محرك Qureo
# ==========================================
class QureoClient:
    BASE = "https://me-tp.qureo.education/api/study"
    LOGIN = "https://me-portal.qureo.education/oauth2/password-login"
    USERINFO = "https://me-portal.qureo.education/oauth2/userinfo"
    TP_HOME = "https://me-tp.qureo.education/"

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/156.0.0.0 Safari/537.36",
            "Content-Type": "application/json",
            "origin": "https://me-portal.qureo.education",
            "referer": "https://me-portal.qureo.education/login",
            "accept-language": "en-US,en;q=0.9,ar;q=0.8",
        })
        self.userinfo = {}
        self.courses = []

    def login(self, student_id, password):
        r = self.session.post(self.LOGIN, data=json.dumps({"student_id": student_id, "password": password}),
                              allow_redirects=False, timeout=TIMEOUT)
        if r.status_code not in (200, 302):
            raise RuntimeError(f"Login failed (HTTP {r.status_code})")
        u = self.session.get(self.USERINFO, timeout=TIMEOUT)
        self.userinfo = safe_json(u) or {}
        if not self.userinfo.get("id"):
            raise RuntimeError("Invalid credentials or missing profile")
        raw = self.userinfo.get("available_courses") or []
        real = [c for c in raw if "trial" not in (c.get("course_code") or "").lower()]
        self.courses = real or raw
        return self.userinfo

    def find_course(self, keyword):
        kw = keyword.lower()
        for c in self.courses:
            text = f"{c.get('course_code', '')} {c.get('content_id', '')}".lower()
            if kw in text:
                return c
        return None

    def _select_course(self, content_id):
        self.session.headers.update({"referer": self.TP_HOME})
        self.session.cookies.set("student_selected_content_id", content_id, domain="me-tp.qureo.education")
        self.session.get(f"{self.TP_HOME}?content_id={content_id}", allow_redirects=False, timeout=TIMEOUT)
        self.session.get(f"{self.BASE}/students/me", allow_redirects=True, timeout=TIMEOUT)

    def _get_section_id(self, content_id):
        data = safe_json(self.session.get(f"{self.BASE}/courses/{content_id}", timeout=TIMEOUT)) or {}
        basic = data.get("basic_section")
        if isinstance(basic, dict) and basic.get("id") is not None:
            return basic["id"]
        sections = data.get("sections")
        if isinstance(sections, list) and sections:
            if isinstance(sections[0], dict) and sections[0].get("id") is not None:
                return sections[0]["id"]
        return 5 if "javascript" in content_id.lower() else None

    def _get_test_result(self, cid, is_review):
        path = "review/result" if is_review else "test/result"
        data = safe_json(self.session.get(f"{self.BASE}/students/chapters/{cid}/{path}", timeout=TIMEOUT))
        if isinstance(data, dict) and "result" in data:
            return data["result"]
        return data or {}

    def _extract_answers(self, result):
        answers = {}
        for c in result.get("choice_results", []):
            correct = next((ch["choice"]["id"] for ch in c.get("choices", []) if ch.get("correct")), None)
            if correct:
                answers[c["question_id"]] = ("choice", correct)
        for d in result.get("description_results", []):
            if d.get("model_answer"):
                answers[d["question_id"]] = ("desc", d["model_answer"])
        return answers

    def _solve_try_talk(self, talk, default_lang):
        talk_type = talk.get("type", "try")
        body = talk.get("body") or {}
        codes = body.get("codes", [])
        if not codes: return
        code = next((c for c in codes if c.get("editable")), codes[0])
        editor_type = body.get("editor_type", "code")
        lang = code.get("lang") or default_lang
        url = f"{self.BASE}/students/lecture-talks/{talk['id']}"

        if editor_type == "demo":
            self.session.put(url, json={"value": {f"{talk_type}_demo": {"lang": lang, "answer": code.get("code") or ""}}}, timeout=TIMEOUT)
            return

        if editor_type in ("part", "line"):
            placeholders = code.get("placeholders") or []
            if not placeholders: return
            partial = [{"name": p.get("name", ""), "code": p.get("model_answer", "")} for p in placeholders]
            r = self.session.put(url, json={"value": {f"{talk_type}_partial": {"lang": lang, "answers": partial}}}, timeout=TIMEOUT)
            if r.status_code != 200:
                values = [p.get("model_answer", "") for p in placeholders]
                self.session.put(url, json={"value": {talk_type: {"lang": lang, "answer": json.dumps({"parts": values})}}}, timeout=TIMEOUT)
            return

        answer = code.get("model_answer") or ""
        if answer:
            self.session.put(url, json={"value": {talk_type: {"lang": lang, "answer": answer}}}, timeout=TIMEOUT)

    def _solve_talk(self, talk, default_lang):
        ttype = talk.get("type")
        body = talk.get("body") or {}
        url = f"{self.BASE}/students/lecture-talks/{talk['id']}"

        if ttype in ("choice_question", "choice_survey"):
            choices = body.get("choices", [])
            if choices:
                self.session.put(url, json={"value": {ttype: {"value": choices[0]["value"]}}}, timeout=TIMEOUT)
        elif ttype == "puzzle":
            model = body.get("model_answer") or [c.get("id", "") for c in (body.get("cards") or []) if isinstance(c, dict) and c.get("id")]
            if model:
                self.session.put(url, json={"value": {"puzzle": {"answer": model}}}, timeout=TIMEOUT)
        elif ttype in ("try", "try_large"):
            self._solve_try_talk(talk, default_lang)

    def _solve_lectures(self, lectures, default_lang):
        for lec in lectures:
            lid = lec["id"]
            self.session.put(f"{self.BASE}/students/lectures/{lid}", timeout=TIMEOUT)
            lec_data = safe_json(self.session.get(f"{self.BASE}/lectures/{lid}", timeout=TIMEOUT)) or {}
            for talk in lec_data.get("talks", []):
                self._solve_talk(talk, default_lang)
            self.session.put(f"{self.BASE}/students/lectures/{lid}/complete", timeout=TIMEOUT)
            time.sleep(0.05)

    def _answer_question(self, qid, typ, val, is_review):
        path = "review-questions" if is_review else "test-questions"
        if typ == "choice":
            self.session.put(f"{self.BASE}/students/{path}/{qid}/answer/choice", json={"choice_id": val}, timeout=TIMEOUT)
        else:
            self.session.put(f"{self.BASE}/students/{path}/{qid}/answer/description", json={"answer_code": val}, timeout=TIMEOUT)

    def _fill_dummy(self, questions, is_review, default_lang):
        for q in questions:
            if not isinstance(q, dict) or "question" not in q: continue
            qid = q["question"]["id"]
            choices = q.get("choices")
            if choices:
                self._answer_question(qid, "choice", choices[0]["id"], is_review)
            elif q.get("descriptions") is not None:
                descs = q.get("descriptions") or []
                editable = next((d for d in descs if isinstance(d, dict) and d.get("editable")), descs[0] if descs else {})
                lang = (editable.get("lang") if isinstance(editable, dict) else None) or default_lang
                dummy = "print()" if "python" in lang.lower() else "console.log();"
                self._answer_question(qid, "desc", dummy, is_review)

    def _submit_answers(self, questions, answers, is_review):
        for q in questions:
            if not isinstance(q, dict) or "question" not in q: continue
            qid = q["question"]["id"]
            if qid in answers:
                typ, val = answers[qid]
                self._answer_question(qid, typ, val, is_review)

    def _solve_chapter(self, cid, is_review, default_lang, update_status):
        ch = safe_json(self.session.get(f"{self.BASE}/chapters/{cid}", timeout=TIMEOUT)) or {}
        if not ch: return 0, 0
        lectures = sorted(ch.get("lectures", []), key=lambda x: x["seq"])
        total = (ch.get("chapter") or {}).get("question_count", 0)
        state = safe_json(self.session.get(f"{self.BASE}/students/chapters/{cid}/test", timeout=TIMEOUT)) or {}
        result = self._get_test_result(cid, is_review)
        correct = result.get("correct_count", 0) or 0

        if not state.get("work_in_process") and state.get("visible_result") and correct >= total:
            return correct, total

        update_status(f"Ch {cid} | Lectures")
        self._solve_lectures(lectures, default_lang)

        if total == 0 or correct >= total:
            return correct, total

        update_status(f"Ch {cid} | Test")
        self.session.put(f"{self.BASE}/students/chapters/{cid}/test", timeout=TIMEOUT)
        time.sleep(0.3)

        questions = safe_json(self.session.get(f"{self.BASE}/chapters/{cid}/test", timeout=TIMEOUT))
        if not isinstance(questions, list) or not questions:
            return correct, total

        answers = self._extract_answers(result)
        if len(answers) < len(questions):
            update_status(f"Ch {cid} | Probing")
            self._fill_dummy(questions, is_review, default_lang)
            time.sleep(1.2)
            result = self._get_test_result(cid, is_review)
            correct = result.get("correct_count", 0) or 0
            answers = self._extract_answers(result)
            if correct >= total: return correct, total
            self.session.put(f"{self.BASE}/students/chapters/{cid}/test", timeout=TIMEOUT)
            time.sleep(0.5)
            questions = safe_json(self.session.get(f"{self.BASE}/chapters/{cid}/test", timeout=TIMEOUT))
            if not isinstance(questions, list) or not questions:
                return correct, total

        update_status(f"Ch {cid} | Solving")
        self._submit_answers(questions, answers, is_review)
        time.sleep(1.2)

        result = self._get_test_result(cid, is_review)
        correct = result.get("correct_count", 0) or 0
        if 0 < correct < total:
            answers = self._extract_answers(result)
            if len(answers) >= total:
                update_status(f"Ch {cid} | Retry")
                self.session.put(f"{self.BASE}/students/chapters/{cid}/test", timeout=TIMEOUT)
                time.sleep(0.5)
                questions = safe_json(self.session.get(f"{self.BASE}/chapters/{cid}/test", timeout=TIMEOUT))
                if isinstance(questions, list) and questions:
                    self._submit_answers(questions, answers, is_review)
                    time.sleep(1.2)
                    result = self._get_test_result(cid, is_review)
                    correct = result.get("correct_count", 0) or 0

        return correct, total

    def run_course(self, course, label, cid_tg, msg_id, bot_app):
        start_t = time.time()
        content_id = course["content_id"]
        default_lang = "python" if "python" in content_id.lower() else "javascript"
        self._select_course(content_id)
        section_id = self._get_section_id(content_id)
        
        if section_id is None:
            _sync_edit(bot_app, cid_tg, msg_id, "❌ Section not found!")
            return None

        chapters = (safe_json(self.session.get(f"{self.BASE}/sections/{section_id}", timeout=TIMEOUT)) or {}).get("chapters", [])
        if not chapters:
            _sync_edit(bot_app, cid_tg, msg_id, "❌ No chapters found!")
            return None

        chapters.sort(key=lambda c: c.get("seq", 0))
        total = len(chapters)
        done = 0
        fail = 0
        total_q = 0
        total_correct = 0
        last_update = 0

        for idx, ch in enumerate(chapters):
            if not USERS.get(cid_tg, {}).get("running"): break
            is_review = ch.get("test_type", "review") == "review"
            
            try:
                correct, t_q = self._solve_chapter(ch["id"], is_review, default_lang, lambda st: None)
                total_q += t_q
                total_correct += correct
                done += 1
            except Exception as exc:
                fail += 1

            if time.time() - last_update > 3:
                pct = int(((idx+1)/total)*100)
                bar = "█"*(pct//10) + "░"*(10-(pct//10))
                txt = (
                    f"<blockquote>⚡ <b>جاري حل {label}...</b>\n"
                    f"━━━━━━━━━━━━━━━━━━━━\n"
                    f"📊 التقدم: <code>[{bar}] {pct}%</code>\n"
                    f"📚 الفصول: <code>{idx+1} / {total}</code>\n"
                    f"⏱ الوقت: {fmt_duration(time.time()-start_t)}</blockquote>"
                )
                _sync_edit(bot_app, cid_tg, msg_id, txt)
                last_update = time.time()

        duration = time.time() - start_t
        DB["success" if done > 0 else "failed"] += 1
        DB["total_seconds"] += int(duration)
        save_db(DB)

        _send_proof(bot_app, label, done, total, total_correct, total_q, duration, cid_tg)

        final = (
            f"<blockquote>🎉 <b>مادة {label} اتحلت!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"👤 المستخدم: <code>{mask_id(cid_tg)}</code>\n"
            f"📚 الفصول: <code>{done} / {total}</code>\n"
            f"💎 الألماس: <code>{total_correct} / {total_q}</code>\n"
            f"⏱ اتحلت في: {fmt_duration(duration)}</blockquote>"
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔗 افتح البوت", url=BOT_LINK, style="success"),
             InlineKeyboardButton("👨‍💻 المطور", url=DEV_ACCOUNT_URL, style="primary")],
            [InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="main_menu", style="primary")]
        ])
        _sync_edit_kb(bot_app, cid_tg, msg_id, final, kb)

        if cid_tg in USERS:
            USERS[cid_tg]["running"] = False
            USERS[cid_tg].pop("login_id", None)
            USERS[cid_tg].pop("password", None)


# ==========================================
# 💰 محرك SPX
# ==========================================
class SPXClient:
    BASE = "https://egy.app.spx-learning-square.com/api/v1"
    ORIGIN = "https://egy.app.spx-learning-square.com"

    def __init__(self):
        self.session = requests.Session()
        self.session.headers.update({
            "User-Agent": "Mozilla/5.0 (X11; Linux x86_64; rv:159.0) Gecko/20100101 Firefox/159.0",
            "Accept": "application/json, text/plain, */*",
            "Content-Type": "application/json",
            "Origin": self.ORIGIN,
            "Referer": f"{self.ORIGIN}/login",
            "Accept-Language": "en-US,en;q=0.9,ar;q=0.8",
        })
        self.subjects = []

    def login(self, login_id, password):
        r = self.session.post(f"{self.BASE}/auth/login", json={"login_id": login_id, "password": password}, timeout=TIMEOUT)
        body = safe_json(r) or {}
        if r.status_code != 200 or not body.get("success"):
            raise RuntimeError(f"SPX login failed (HTTP {r.status_code})")
        me = safe_json(self.session.get(f"{self.BASE}/auth/me", timeout=TIMEOUT)) or {}
        userinfo = me.get("data") or body.get("data") or {}
        if not userinfo.get("id"):
            raise RuntimeError("SPX profile unavailable")
        raw = (safe_json(self.session.get(f"{self.BASE}/subjects", timeout=TIMEOUT)) or {}).get("data") or []
        valid = [s for s in raw if s.get("kind") != "game" and (s.get("total_items") or 0) > 0]
        self.subjects = valid or [s for s in raw if s.get("kind") != "game"]
        return userinfo

    def _get_curriculum(self, subject_id):
        data = (safe_json(self.session.get(f"{self.BASE}/subjects/{subject_id}/curriculum", timeout=TIMEOUT)) or {}).get("data")
        return data if isinstance(data, list) else []

    def _solve_chapter(self, subject_id, chapter_id):
        r = self.session.get(f"{self.BASE}/chapters/{chapter_id}/blocks", timeout=TIMEOUT)
        if r.status_code != 200: return False
        data = (safe_json(r) or {}).get("data") or {}
        chapter_info = data.get("chapter") or {}
        if chapter_info.get("is_completed"): return True

        cleared = set(chapter_info.get("cleared_block_ids") or [])
        q_blocks = [b for b in (data.get("blocks") or []) if b.get("type") == "question" and b.get("id") not in cleared]

        for block in q_blocks:
            for opt in (block.get("options") or []):
                ans_r = self.session.post(f"{self.BASE}/chapters/{chapter_id}/answer",
                    json={"block_id": block["id"], "selected_option_id": opt["id"], "hint_used": 0}, timeout=TIMEOUT)
                ans_data = (safe_json(ans_r) or {}).get("data") or {}
                if ans_r.status_code == 200 and ans_data.get("is_correct"): break
                time.sleep(0.03)

        comp_r = self.session.post(f"{self.BASE}/chapters/{chapter_id}/complete", json={}, timeout=TIMEOUT)
        comp_body = safe_json(comp_r) or {}
        if comp_r.status_code == 200 and comp_body.get("success"):
            self.session.post(f"{self.BASE}/subjects/{subject_id}/achievements/unlock", json={}, timeout=TIMEOUT)
            return True
        return False

    def _complete_review(self, review_id):
        self.session.get(f"{self.BASE}/reviews/{review_id}/items", timeout=TIMEOUT)
        r = self.session.post(f"{self.BASE}/reviews/{review_id}/complete", json={}, timeout=TIMEOUT)
        return r.status_code == 200 and bool((safe_json(r) or {}).get("success"))

    def _solve_test(self, test_id):
        known_correct = {}
        tried_wrong = {}
        best_passed = False

        for rnd in range(1, 11):
            start_r = self.session.post(f"{self.BASE}/tests/{test_id}/start", json={}, timeout=TIMEOUT)
            if start_r.status_code != 200: return best_passed
            data = (safe_json(start_r) or {}).get("data") or {}
            test_questions = data.get("test_questions") or []
            options_dict = data.get("options") or {}
            if not test_questions: return False

            chosen_map = {}
            for tq in test_questions:
                tq_id = tq["id"]
                q_id = str(tq["question_id"])
                opts = options_dict.get(q_id) or []
                if not opts: continue
                if q_id in known_correct:
                    selected_id = known_correct[q_id]
                else:
                    bad = tried_wrong.get(q_id, set())
                    selected_id = next((o["id"] for o in opts if o["id"] not in bad), opts[0]["id"])
                chosen_map[tq_id] = (q_id, selected_id)
                self.session.put(f"{self.BASE}/tests/{test_id}/questions/{tq_id}/answer", json={"selected_option_id": selected_id}, timeout=TIMEOUT)

            sub_r = self.session.post(f"{self.BASE}/tests/{test_id}/submit", json={}, timeout=TIMEOUT)
            sub_body = safe_json(sub_r) or {}
            if sub_r.status_code != 200 or not sub_body.get("success"): return best_passed

            sub_data = sub_body.get("data") or {}
            resp_info = sub_data.get("response") or {}
            score = resp_info.get("total_score", 0) or 0
            if resp_info.get("passed"): best_passed = True

            for qr in sub_data.get("question_responses") or []:
                tq_id = qr.get("test_question_id")
                if tq_id not in chosen_map: continue
                q_id, opt_id = chosen_map[tq_id]
                if qr.get("correct_option_id") is not None:
                    known_correct[q_id] = qr["correct_option_id"]
                elif qr.get("is_correct"):
                    known_correct[q_id] = opt_id
                else:
                    tried_wrong.setdefault(q_id, set()).add(opt_id)

            if score >= 100: return True
            time.sleep(0.3)
        return best_passed

    def run_all(self, cid_tg, msg_id, bot_app):
        start_t = time.time()
        if not self.subjects:
            _sync_edit(bot_app, cid_tg, msg_id, "❌ لا توجد مواد مالية.")
            return

        done_total = 0
        fail_total = 0

        for sub in self.subjects:
            if not USERS.get(cid_tg, {}).get("running"): break
            sid = sub["id"]
            label = sub.get("name") or f"Financial Literacy ({sid})"
            self.session.headers.update({"Referer": f"{self.ORIGIN}/subjects/{sid}/curriculum"})
            self.session.post(f"{self.BASE}/subjects/{sid}/media-cookie", json={}, timeout=TIMEOUT)

            curriculum = self._get_curriculum(sid)
            all_items = [item for unit in curriculum for item in (unit.get("items") or [])]
            total = len(all_items)
            last_update = 0

            while USERS.get(cid_tg, {}).get("running"):
                curriculum = self._get_curriculum(sid)
                if not curriculum: break
                all_items = [item for unit in curriculum for item in (unit.get("items") or [])]
                done_count = sum(1 for item in all_items if item.get("is_completed"))
                
                if time.time() - last_update > 3:
                    pct = int((done_count/max(len(all_items), 1))*100)
                    bar = "█"*(pct//10) + "░"*(10-(pct//10))
                    txt = (
                        f"<blockquote>⚡ <b>جاري حل الثقافة المالية...</b>\n"
                        f"━━━━━━━━━━━━━━━━━━━━\n"
                        f"📊 التقدم: <code>[{bar}] {pct}%</code>\n"
                        f"📚 العناصر: <code>{done_count} / {len(all_items)}</code>\n"
                        f"⏱ الوقت: {fmt_duration(time.time()-start_t)}</blockquote>"
                    )
                    _sync_edit(bot_app, cid_tg, msg_id, txt)
                    last_update = time.time()

                next_item = None
                for idx, unit in enumerate(curriculum, 1):
                    for item in unit.get("items") or []:
                        if item.get("is_unlocked") and not item.get("is_completed"):
                            next_item = item
                            break
                    if next_item: break

                if not next_item: break

                item_id = next_item["id"]
                item_type = next_item.get("item_type", "")

                try:
                    if item_type == "chapter":
                        ok = self._solve_chapter(sid, item_id)
                    elif item_type == "review":
                        ok = self._complete_review(item_id)
                    elif item_type == "test":
                        ok = self._solve_test(item_id)
                    else: break
                except requests.exceptions.Timeout:
                    time.sleep(1); continue
                except Exception: break

                if ok:
                    done_total += 1
                else:
                    fail_total += 1
                    break
                time.sleep(0.1)

        duration = time.time() - start_t
        DB["success" if done_total > 0 else "failed"] += 1
        DB["total_seconds"] += int(duration)
        save_db(DB)

        _send_proof(bot_app, "الثقافة المالية", done_total, done_total + fail_total, done_total, done_total + fail_total, duration, cid_tg)

        final = (
            f"<blockquote>🎉 <b>الثقافة المالية اتحلت!</b>\n"
            f"━━━━━━━━━━━━━━━━━━━━\n"
            f"👤 المستخدم: <code>{mask_id(cid_tg)}</code>\n"
            f"📚 العناصر: <code>{done_total} / {done_total + fail_total}</code>\n"
            f"⏱ اتحلت في: {fmt_duration(duration)}</blockquote>"
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔗 افتح البوت", url=BOT_LINK, style="success"),
             InlineKeyboardButton("👨‍💻 المطور", url=DEV_ACCOUNT_URL, style="primary")],
            [InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="main_menu", style="primary")]
        ])
        _sync_edit_kb(bot_app, cid_tg, msg_id, final, kb)

        if cid_tg in USERS:
            USERS[cid_tg]["running"] = False
            USERS[cid_tg].pop("login_id", None)
            USERS[cid_tg].pop("password", None)

# ==========================================
# 📢 إرسال الإثبات
# ==========================================
def _send_proof(bot_app, label, done, total, correct, total_q, duration, cid_tg):
    masked = mask_id(cid_tg)
    proof = (
        f"<blockquote>🎉 <b>مادة اتحلت</b>\n"
        f"━━━━━━━━━━━━━━━━━━━━\n"
        f"👤 المستخدم: <code>{masked}</code>\n"
        f"🆔 المنصة: <code>{masked}</code>\n"
        f"📚 المادة: <b>{label}</b>\n"
        f"📖 الفصول: <code>{done} / {total}</code>\n"
        f"💎 الألماس: <code>{correct} / {total_q}</code>\n"
        f"⏱ اتحلت في: {fmt_duration(duration)}</blockquote>"
    )
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔗 افتح البوت", url=BOT_LINK, style="success"),
         InlineKeyboardButton("👨‍💻 المطور", url=DEV_ACCOUNT_URL, style="primary")]
    ])
    try: _run_async(bot_app.bot.send_message(OWNER_ID, proof, parse_mode="HTML", reply_markup=kb))
    except: pass
    try: _run_async(bot_app.bot.send_message(PROOF_CHANNEL_USERNAME, proof, parse_mode="HTML", reply_markup=kb))
    except Exception as e: logger.error(f"Proof channel: {e}")

# ==========================================
# 🔁 Async Helpers
# ==========================================
def _run_async(coro):
    try:
        loop = asyncio.new_event_loop()
        return loop.run_until_complete(coro)
    except: pass

def _sync_edit(bot_app, cid, mid, text):
    try: _run_async(bot_app.bot.edit_message_text(chat_id=cid, message_id=mid, text=text, parse_mode="HTML"))
    except: pass

def _sync_edit_kb(bot_app, cid, mid, text, kb):
    try: _run_async(bot_app.bot.edit_message_text(chat_id=cid, message_id=mid, text=text, reply_markup=kb, parse_mode="HTML"))
    except: pass

# ==========================================
# 🎨 لوحات المفاتيح
# ==========================================
def get_main_keyboard(user_id):
    rows = [
        [InlineKeyboardButton("☕ لغات (برمجة)", callback_data="cat_lang", style="success"),
         InlineKeyboardButton("💼 الثقافة المالية", callback_data="sel_spx", style="success")],
        [InlineKeyboardButton("📢 قناة المطور", url=DEV_CHANNEL_URL, style="primary"),
         InlineKeyboardButton("🛡 قناة الثقة", url=PROOF_CHANNEL_URL, style="primary")],
        [InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="main_menu", style="primary")]
    ]
    if user_id == OWNER_ID:
        rows.insert(0, [InlineKeyboardButton("👑 لوحة التحكم (Admin)", callback_data="admin_panel", style="danger")])
    return InlineKeyboardMarkup(rows)

def get_langs_keyboard():
    rows = [
        [InlineKeyboardButton("1️⃣ حل أولى ثانوي", callback_data="grade_1", style="success"),
         InlineKeyboardButton("2️⃣ حل ثانية ثانوي", callback_data="grade_2", style="success")],
        [InlineKeyboardButton("⬅️ رجوع", callback_data="main_menu", style="danger")]
    ]
    return InlineKeyboardMarkup(rows)

def get_grade2_subjects_keyboard():
    rows = [
        [InlineKeyboardButton("☕ حل جافا سكريبت", callback_data="sel_js_2", style="primary")],
        [InlineKeyboardButton("🐍 حل بايثون", callback_data="sel_python_2", style="primary")],
        [InlineKeyboardButton("⬅️ رجوع", callback_data="cat_lang", style="danger")]
    ]
    return InlineKeyboardMarkup(rows)

def get_admin_keyboard():
    rows = [
        [InlineKeyboardButton("📊 الإحصائيات الشاملة", callback_data="admin_stats", style="success")],
        [InlineKeyboardButton("📢 إرسال إذاعة", callback_data="admin_broadcast", style="primary")],
        [InlineKeyboardButton("🚫 حظر مستخدم", callback_data="admin_ban", style="danger"),
         InlineKeyboardButton("✅ فك الحظر", callback_data="admin_unban", style="success")],
        [InlineKeyboardButton("⬅️ رجوع", callback_data="main_menu", style="primary")]
    ]
    return InlineKeyboardMarkup(rows)

async def _send_welcome(chat_id, context, name):
    text = f"<blockquote>✨ أهلاً بك يا <b>{name}</b> في بوت <b>Qureo</b> 🧩\nاختر نوع التعليم أو المادة المطلوبة:</blockquote>"
    try:
        await context.bot.send_animation(chat_id=chat_id, animation=WELCOME_GIF, caption=text,
            reply_markup=get_main_keyboard(chat_id), parse_mode="HTML", api_kwargs={"message_effect_id": EFFECT_FIRE})
    except:
        await context.bot.send_message(chat_id, text, reply_markup=get_main_keyboard(chat_id), parse_mode="HTML", api_kwargs={"message_effect_id": EFFECT_FIRE})

# ==========================================
# 🚀 أوامر البوت
# ==========================================
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cid = update.effective_chat.id
    if DB.get("banned", {}).get(str(cid)):
        await update.message.reply_text("🚫 أنت محظور من استخدام البوت.")
        return
        
    if cid not in DB["users"]:
        DB["users"].append(cid)
        save_db(DB)

    if not await check_sub(context.bot, cid):
        await send_sub_msg(cid, context)
        return

    await _send_welcome(cid, context, update.effective_user.first_name)

async def cmd_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    USERS[update.effective_chat.id] = {"running": False}
    await update.message.reply_text("✅ تم الإلغاء.")

async def cmd_admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cid = update.effective_chat.id
    if cid != OWNER_ID:
        await update.message.reply_text("⛔ هذا الأمر للمطور فقط.")
        return
    await update.message.reply_text("👑 <b>لوحة تحكم المطور</b>\n\nاختر الإجراء المطلوب:", 
                                    reply_markup=get_admin_keyboard(), parse_mode="HTML")

# ==========================================
# 🧠 استقبال الأزرار
# ==========================================
async def cb_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    cid = q.message.chat.id
    mid = q.message.message_id
    user_id = q.from_user.id

    if q.data == "check_sub":
        if await check_sub(context.bot, cid):
            await q.answer("✅ تم التحقق بنجاح!")
            try: await q.message.delete()
            except: pass
            await _send_welcome(cid, context, q.from_user.first_name)
        else:
            await q.answer("❌ أنت لم تشترك في القنوات بعد!", show_alert=True)
        return

    if not await check_sub(context.bot, cid):
        await q.answer("⚠️ اشترك في القنوات أولاً!", show_alert=True)
        return

    if cid not in USERS: USERS[cid] = {"running": False}

    # ========== لوحة التحكم (Admin) ==========
    if q.data.startswith("admin_"):
        if user_id != OWNER_ID:
            await q.answer("⛔ للمطور فقط!", show_alert=True)
            return

        if q.data == "admin_panel":
            await q.answer("👑")
            await context.bot.edit_message_text(chat_id=cid, message_id=mid, text="👑 <b>لوحة تحكم المطور</b>\n\nاختر الإجراء المطلوب:",
                reply_markup=get_admin_keyboard(), parse_mode="HTML")
            return

        if q.data == "admin_stats":
            vip_count = 0
            txt = (
                f"<blockquote>📊 <b>الإحصائيات الشاملة</b>\n"
                f"━━━━━━━━━━━━━━━━━━━━\n"
                f"👥 <b>المستخدمين:</b> <code>{len(DB.get('users', []))}</code>\n"
                f"✅ <b>عمليات ناجحة:</b> <code>{DB.get('success', 0)}</code>\n"
                f"❌ <b>عمليات فاشلة:</b> <code>{DB.get('failed', 0)}</code>\n"
                f"🚫 <b>محظورين:</b> <code>{len(DB.get('banned', {}))}</code>\n"
                f"⏱ <b>إجمالي وقت الحل:</b> {fmt_duration(DB.get('total_seconds', 0))}\n"
                f"📅 <b>التاريخ:</b> {datetime.now().strftime('%Y-%m-%d %H:%M')}\n"
                f"</blockquote>"
            )
            kb = InlineKeyboardMarkup([[InlineKeyboardButton("⬅️ رجوع", callback_data="admin_panel", style="primary")]])
            await context.bot.edit_message_text(chat_id=cid, message_id=mid, text=txt, reply_markup=kb, parse_mode="HTML")
            await q.answer("📊")
            return

        if q.data == "admin_broadcast":
            await q.answer("📢")
            await context.bot.edit_message_text(chat_id=cid, message_id=mid,
                text="<blockquote>📢 <b>إرسال إذاعة</b>\n\nأرسل الرسالة الآن ليتم إرسالها لجميع المستخدمين:</blockquote>",
                parse_mode="HTML")
            context.user_data["admin_action"] = "broadcast"
            return

        if q.data == "admin_ban":
            await q.answer("🚫")
            await context.bot.edit_message_text(chat_id=cid, message_id=mid,
                text="<blockquote>🚫 <b>حظر مستخدم</b>\n\nأرسل الأيدي (ID) الخاص بالمستخدم لحظره:</blockquote>",
                parse_mode="HTML")
            context.user_data["admin_action"] = "ban"
            return

        if q.data == "admin_unban":
            await q.answer("✅")
            await context.bot.edit_message_text(chat_id=cid, message_id=mid,
                text="<blockquote>✅ <b>فك الحظر</b>\n\nأرسل الأيدي (ID) الخاص بالمستخدم لفك الحظر عنه:</blockquote>",
                parse_mode="HTML")
            context.user_data["admin_action"] = "unban"
            return

    # القائمة الرئيسية
    if q.data == "main_menu":
        await q.answer("🏠")
        await _send_welcome(cid, context, q.from_user.first_name)
        return

    # اختيار اللغات (يظهر الصفوف)
    if q.data == "cat_lang":
        await q.answer("🌐")
        await context.bot.edit_message_text(chat_id=cid, message_id=mid, 
            text="<blockquote>🌐 <b>لغات</b>\n\nاختر الصف الدراسي:</blockquote>",
            reply_markup=get_langs_keyboard(), parse_mode="HTML")
        return

    # اختيار أولى ثانوي
    if q.data == "grade_1":
        USERS[cid] = {"running": False, "platform": "js_1"}
        await q.answer("✅ اخترت أولى ثانوي")
        await context.bot.edit_message_text(chat_id=cid, message_id=mid,
            text="<blockquote>1️⃣ <b>حل أولى ثانوي - جافا سكريبت</b>\n\n📝 أرسل كود الطالب:\n💡 /cancel للإلغاء</blockquote>", 
            parse_mode="HTML")
        return

    # اختيار ثانية ثانوي
    if q.data == "grade_2":
        await q.answer("✅ اخترت ثانية ثانوي")
        await context.bot.edit_message_text(chat_id=cid, message_id=mid,
            text="<blockquote>2️⃣ <b>حل ثانية ثانوي</b>\n\nاختر المادة:</blockquote>",
            reply_markup=get_grade2_subjects_keyboard(), parse_mode="HTML")
        return

    if q.data == "sel_js_2":
        USERS[cid] = {"running": False, "platform": "js_2"}
        await q.answer("✅ اخترت JavaScript")
        await context.bot.edit_message_text(chat_id=cid, message_id=mid,
            text="<blockquote>☕ <b>JavaScript (ثانية ثانوي)</b>\n\n📝 أرسل كود الطالب:\n💡 /cancel للإلغاء</blockquote>", 
            parse_mode="HTML")
        return

    if q.data == "sel_python_2":
        USERS[cid] = {"running": False, "platform": "python_2"}
        await q.answer("✅ اخترت Python")
        await context.bot.edit_message_text(chat_id=cid, message_id=mid,
            text="<blockquote>🐍 <b>Python (ثانية ثانوي)</b>\n\n📝 أرسل كود الطالب:\n💡 /cancel للإلغاء</blockquote>", 
            parse_mode="HTML")
        return

    if q.data == "sel_spx":
        USERS[cid] = {"running": False, "platform": "spx"}
        await q.answer("✅ اخترت الثقافة المالية")
        await context.bot.edit_message_text(chat_id=cid, message_id=mid,
            text="<blockquote>💼 <b>الثقافة المالية</b>\n\n📝 أرسل كود الطالب:\n💡 /cancel للإلغاء</blockquote>", 
            parse_mode="HTML")
        return

    # بدء الحل
    if q.data == "start_solve":
        u = USERS.get(cid, {})
        if not u.get("platform") or not u.get("login_id") or not u.get("password"):
            await q.answer("⚠️ البيانات ناقصة!", alert=True); return
        if u.get("running"):
            await q.answer("⚠️ الحل شغال بالفعل!", alert=True); return
            
        u["running"] = True
        await q.answer("🚀 بدأ الحل!")
        await context.bot.edit_message_text(chat_id=cid, message_id=mid, text="<blockquote>⚡ جاري البدء...</blockquote>", parse_mode="HTML")
            
        plat = u["platform"]
        args = (cid, mid, u["login_id"], u["password"], context.application)
        
        if plat == "js_1":
            threading.Thread(target=lambda: run_qureo_sync(args, "javascript", "JavaScript (أولى ثانوي)"), daemon=True).start()
        elif plat == "js_2":
            threading.Thread(target=lambda: run_qureo_sync(args, "javascript", "JavaScript (ثانية ثانوي)"), daemon=True).start()
        elif plat == "python_2":
            threading.Thread(target=lambda: run_qureo_sync(args, "python", "Python (ثانية ثانوي)"), daemon=True).start()
        elif plat == "spx":
            threading.Thread(target=lambda: run_spx_sync(args), daemon=True).start()
        return

def run_qureo_sync(args, kw, label):
    cid, mid, sid, pw, app = args
    try:
        c = QureoClient()
        c.login(sid, pw)
        course = c.find_course(kw)
        if not course:
            _sync_edit(app, cid, mid, f"❌ المادة ({label}) غير موجودة في حسابك.\nتأكد أنك مسجل في الصف الصحيح.")
            if cid in USERS: USERS[cid]["running"] = False
            return
        c.run_course(course, label, cid, mid, app)
    except Exception as e:
        logger.error(f"Qureo error: {e}")
        _sync_edit(app, cid, mid, f"❌ حدث خطأ أثناء الحل.")
        if cid in USERS: USERS[cid]["running"] = False

def run_spx_sync(args):
    cid, mid, sid, pw, app = args
    try:
        c = SPXClient()
        c.login(sid, pw)
        c.run_all(cid, mid, app)
    except Exception as e:
        logger.error(f"SPX error: {e}")
        _sync_edit(app, cid, mid, f"❌ حدث خطأ في الثقافة المالية.")
        if cid in USERS: USERS[cid]["running"] = False

# ==========================================
# 🆔 استقبال البيانات (مع أوامر المطور)
# ==========================================
async def msg_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    cid = update.effective_chat.id
    txt = (update.message.text or "").strip()
    
    if txt.startswith("/"): return

    # --- أوامر المطور ---
    admin_action = context.user_data.get("admin_action")
    if admin_action and cid == OWNER_ID:
        if admin_action == "broadcast":
            context.user_data["admin_action"] = None
            msg = await update.message.reply_text("⏳ جاري الإرسال...")
            users = DB.get("users", [])
            sent = 0
            for u in users:
                try:
                    await context.bot.send_message(u, f"<blockquote>📢 <b>إعلان إداري:</b>\n\n{txt}</blockquote>", parse_mode="HTML")
                    sent += 1
                    await asyncio.sleep(0.05)
                except: pass
            await msg.edit_text(f"✅ <b>تم الإذاعة!</b>\n\n📤 نجح: <code>{sent}</code>\n🚫 فشل: <code>{len(users)-sent}</code>", parse_mode="HTML")
            return
            
        if admin_action == "ban":
            context.user_data["admin_action"] = None
            if not txt.isdigit():
                await update.message.reply_text("⚠️ أرسل أيدي رقمي صحيح!")
                return
            DB["banned"][txt] = True
            save_db(DB)
            await update.message.reply_text(f"🚫 <b>تم الحظر</b>\n👤 الأيدي: <code>{mask_id(txt)}</code>", parse_mode="HTML")
            return

        if admin_action == "unban":
            context.user_data["admin_action"] = None
            if not txt.isdigit():
                await update.message.reply_text("⚠️ أرسل أيدي رقمي صحيح!")
                return
            if txt in DB["banned"]:
                del DB["banned"][txt]
                save_db(DB)
                await update.message.reply_text(f"✅ <b>تم فك الحظر</b>\n👤 الأيدي: <code>{mask_id(txt)}</code>", parse_mode="HTML")
            else:
                await update.message.reply_text("⚠️ هذا المستخدم غير محظور بالفعل.")
            return

    # --- استقبال بيانات الحل ---
    if cid not in USERS or not USERS[cid].get("platform"): return
    if USERS[cid].get("running"): return

    if "login_id" not in USERS[cid]:
        USERS[cid]["login_id"] = txt
        await update.message.reply_text("<blockquote>🔑 <b>كلمة المرور</b>\n\n📝 أرسل كلمة المرور الآن:\n💡 /cancel للإلغاء</blockquote>", parse_mode="HTML")
        return

    USERS[cid]["password"] = txt
    try: await update.message.delete()
    except: pass
    
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🚀 بدء الحل التلقائي", callback_data="start_solve", style="success")],
        [InlineKeyboardButton("🏠 القائمة الرئيسية", callback_data="main_menu", style="primary")]
    ])
    
    await context.bot.send_message(cid,
        f"<blockquote>✅ <b>تم حفظ البيانات</b>\n\n"
        f"👤 الكود: <code>{mask_id(USERS[cid]['login_id'])}</code>\n"
        f"🔐 الباسورد: <code>{'*'*len(txt)}</code>\n\n"
        f"⚡ اضغط الزر أدناه للبدء:</blockquote>",
        reply_markup=kb, parse_mode="HTML")

# ==========================================
# 🚀 تشغيل البوت
# ==========================================


# ---- Web interface ----
import uuid
from flask import Flask, request, jsonify, render_template_string

web_app = Flask(__name__)
TASKS = {}
TASK_LOCK = threading.Lock()

class _WebBot:
    def __init__(self, task_id): self.task_id = task_id
    async def edit_message_text(self, **kwargs):
        with TASK_LOCK:
            if self.task_id in TASKS:
                TASKS[self.task_id]["message"] = str(kwargs.get("text", ""))
        return True
    async def send_message(self, *args, **kwargs): return True

class _WebApp:
    def __init__(self, task_id): self.bot = _WebBot(task_id)

def _web_worker(task_id, platform, login_id, password):
    USERS[task_id] = {"running": True}
    with TASK_LOCK:
        TASKS[task_id]["state"] = "running"
        TASKS[task_id]["message"] = "جارٍ تسجيل الدخول..."
    try:
        fake_app = _WebApp(task_id)
        if platform in ("js_1", "js_2", "python_2"):
            client = QureoClient()
            client.login(login_id, password)
            keyword = "python" if platform == "python_2" else "javascript"
            label = {"js_1":"JavaScript - أولى ثانوي","js_2":"JavaScript - ثانية ثانوي","python_2":"Python - ثانية ثانوي"}[platform]
            course = client.find_course(keyword)
            if not course: raise RuntimeError("المادة غير موجودة")
            client.run_course(course, label, task_id, 0, fake_app)
        elif platform == "spx":
            client = SPXClient()
            client.login(login_id, password)
            client.run_all(task_id, 0, fake_app)
        else:
            raise RuntimeError("اختيار غير صحيح")
        with TASK_LOCK:
            TASKS[task_id]["state"] = "done"
            if not TASKS[task_id]["message"]: TASKS[task_id]["message"] = "انتهت العملية."
    except Exception:
        logger.exception("Web task failed")
        with TASK_LOCK:
            TASKS[task_id]["state"] = "error"
            TASKS[task_id]["message"] = "تعذر إكمال العملية. راجع بيانات الدخول أو اتصال الإنترنت."
    finally:
        USERS[task_id] = {"running": False}

@web_app.get("/")
def _home():
    return render_template_string(WEB_HTML)

@web_app.post("/api/start")
def _start():
    data = request.get_json(silent=True) or {}
    login_id = str(data.get("login_id", "")).strip()
    password = str(data.get("password", ""))
    platform = str(data.get("platform", ""))
    if not login_id or not password: return jsonify(error="اكتب اسم المستخدم وكلمة المرور."), 400
    if platform not in ("js_1","js_2","python_2","spx"): return jsonify(error="اختار المادة."), 400
    task_id = uuid.uuid4().hex
    with TASK_LOCK: TASKS[task_id] = {"state":"queued","message":"تم استلام الطلب..."}
    threading.Thread(target=_web_worker,args=(task_id,platform,login_id,password),daemon=True).start()
    return jsonify(task_id=task_id)

@web_app.get("/api/status/<task_id>")
def _status(task_id):
    with TASK_LOCK:
        task = TASKS.get(task_id)
        if not task: return jsonify(error="الطلب غير موجود"), 404
        return jsonify(task)

WEB_HTML = r"""<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>المساعد الدراسي</title><style>
*{box-sizing:border-box}body{margin:0;background:#0b1020;color:#f4f6ff;font-family:Tahoma,Arial,sans-serif;min-height:100vh;display:grid;place-items:center;padding:18px}
.card{width:min(100%,470px);background:#151d33;border:1px solid #2b385b;border-radius:22px;padding:25px;box-shadow:0 20px 70px #0007}
h1{margin:0 0 8px;font-size:25px}.sub{color:#aab6d3;line-height:1.7;margin:0 0 22px}
label{display:block;margin:15px 0 8px;color:#dce4ff;font-size:14px}
input,select{width:100%;padding:14px;border-radius:12px;border:1px solid #39496f;background:#0d1427;color:white;font-size:16px}
button{width:100%;margin-top:20px;border:0;border-radius:12px;padding:15px;background:#8265ff;color:white;font-size:17px;font-weight:bold}
button:disabled{opacity:.55}.status{margin-top:18px;background:#0d1427;border:1px solid #29395e;padding:15px;border-radius:12px;line-height:1.8;white-space:pre-wrap;min-height:54px}
.small{font-size:12px;color:#91a0c3;line-height:1.7;margin-top:15px}
</style></head><body><main class="card">
<h1>⚡ المساعد الدراسي</h1><p class="sub">اختار المنصة واكتب بيانات الدخول لبدء تشغيل المحرك.</p>
<form id="form">
<label>المنصة / المادة</label><select id="platform">
<option value="js_1">Qureo — JavaScript أولى ثانوي</option>
<option value="js_2">Qureo — JavaScript ثانية ثانوي</option>
<option value="python_2">Qureo — Python ثانية ثانوي</option>
<option value="spx">SPX — الثقافة المالية</option></select>
<label>اسم المستخدم / كود الطالب</label><input id="login_id" autocomplete="username" required>
<label>كلمة المرور</label><input id="password" type="password" autocomplete="current-password" required>
<button id="submit">🚀 بدء العملية</button></form>
<div class="status" id="status">جاهز.</div>
<p class="small">شغّل التطبيق محليًا فقط، ولا تشارك بيانات حسابك مع أي شخص.</p></main>
<script>
const form=document.getElementById('form'),btn=document.getElementById('submit'),box=document.getElementById('status');let timer;
form.addEventListener('submit',async e=>{e.preventDefault();btn.disabled=true;box.textContent='جارٍ الاتصال...';
try{let r=await fetch('/api/start',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({platform:platform.value,login_id:login_id.value,password:password.value})});let d=await r.json();if(!r.ok)throw Error(d.error||'تعذر بدء العملية');password.value='';box.textContent='تم استلام الطلب...';if(timer)clearInterval(timer);
timer=setInterval(async()=>{try{let x=await fetch('/api/status/'+d.task_id),s=await x.json();box.textContent=s.message||s.state;if(s.state==='done'||s.state==='error'){clearInterval(timer);btn.disabled=false}}catch(_){clearInterval(timer);btn.disabled=false;box.textContent='انقطع الاتصال.'}},1500)
}catch(err){box.textContent=err.message;btn.disabled=false}});
</script></body></html>"""

if __name__ == "__main__":
    web_app.run(host="127.0.0.1", port=5000, debug=False)
