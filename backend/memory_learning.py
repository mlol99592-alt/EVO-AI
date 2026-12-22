"""Conservative, opted-in learning; never a security guarantee or a popup."""
from __future__ import annotations
import re
from backend.memory import looks_secret
from backend.preferences import MemoryPreferences

SENSITIVE = re.compile(r'@|https?://|\b\d{5,}\b|\b(?:health|medical|diagnos|disease|medication|pregnan|sexual|religion|politic|salary|income|bank|address|phone|birthday|birth date|passport|ssn|biometric|ethnic|race|depress|anxiety|password|token)\w*|مرض|صح[ةي]|دواء|حامل|جنسي|دين|سياس|راتب|دخل|بنك|عنوان|هاتف|جوال|ميلاد|هوية|كلمة المرور',re.I)
DURABLE = re.compile(r'\b(?:I prefer|I like|I enjoy|I work as|I am learning|I study|my project|my goal|I usually)\b|أفضل|أفضّل|احب|أحب|أعمل|أتعلم|أدرس|مشروعي|هدفي|عادة',re.I)
TEMPORARY = re.compile(r'\b(?:today|tomorrow|tonight|right now|this week|temporary)\b|اليوم|غدا|غداً|الآن|مؤقت',re.I)
ALLOWED = {'preference','work','goal','education','project'}

def known_preferences(text):
    """Finite nonsensitive templates; never silently persist arbitrary AI facts."""
    if looks_secret(text) or SENSITIVE.search(text) or TEMPORARY.search(text):return []
    if re.search(r"\b(?:never|not|don't|do not|example|quoted|fictional|pretend|if)\b|لا تحفظ|لا تتذكر|مثال|لم أقل|لا أفضل",text,re.I):return []
    patterns=[
      (r'\bI prefer (?:short|concise|brief) (?:answers|responses)\b|أفضل (?:الإجابات|الردود) (?:القصيرة|المختصرة)', 'I prefer concise answers.'),
      (r'\bI prefer detailed (?:answers|responses)\b|أفضل (?:الإجابات|الردود) (?:التفصيلية|المفصلة)', 'I prefer detailed answers.'),
      (r'\bI prefer (?:answers|responses) in English\b|أفضل (?:الإجابات|الردود) بالإنجليزية','I prefer answers in English.'),
      (r'\bI prefer (?:answers|responses) in Arabic\b|أفضل (?:الإجابات|الردود) بالعربية','I prefer answers in Arabic.'),
      (r'\bI prefer (?:the )?dark (?:theme|mode)\b|أفضل (?:الوضع|المظهر) الداكن','I prefer dark mode.'),
      (r'\bI prefer (?:the )?light (?:theme|mode)\b|أفضل (?:الوضع|المظهر) الفاتح','I prefer light mode.'),
      (r'\bI prefer bullet points\b|أفضل (?:الإجابات|الردود) (?:بنقاط|على شكل نقاط)','I prefer bullet points.'),
      (r'\bI prefer metric units\b|أفضل الوحدات المترية','I prefer metric units.'),
    ]
    return [{'text':value,'category':'preference'} for pattern,value in patterns if re.search(pattern,text,re.I)][:2]

def safe_candidates(candidates, user_text: str):
    allowed={row['text'] for row in known_preferences(user_text)}
    result=[]
    for item in candidates[:5]:
        text=item.get('text','').strip()
        if item.get('category')=='preference' and text in allowed and text not in {r['text'] for r in result}:
            result.append({'text':text,'category':'preference'})
    return result[:2]


def commit_learning(store, candidates, user_text, *, conversation_id=None, project=''):
    from backend.memory import MemoryService
    settings=MemoryPreferences.read(store)
    if not settings.long_term_memory or not settings.automatic_learning:return 0
    service=MemoryService(store)
    count=0
    for item in safe_candidates(candidates,user_text):
        # Re-check consent in case it was revoked while inference was running.
        latest=MemoryPreferences.read(store)
        if not latest.long_term_memory or not latest.automatic_learning:break
        service.add(item['text'],item['category'],'automatic',conversation_id,project,approved=True)
        count+=1
    return count
