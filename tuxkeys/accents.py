"""Relatives of a letter, offered when it is held. Most used first."""

_TABLE = """aãáâàäåāăąæª cçćčċĉ dđðď eéêèëēėęěəẽ gğģġĝ hħĥ iíîìïīįıĩ jĵ kķ lłļľĺ nñńňņŋ oõóôòöøōőœº rřŕ sßśšşșŝ tţťțþ uúûùüūůűųũ wŵ yýÿŷ zžźż
1¹½⅓¼ 2²⅔ 3³¾ 0°∅ -–—•· .…· ,‚„ ?¿ !¡ '‘’‚‹› "“”„«» /÷\\ =≠≈± +± *×• <≤« >≥» %‰ $€£¥¢₹₽₩₺ (⟨{[ )⟩}]
еёєѐ иїіѝй гґѓ кќ уўұү нңҥ оөӧ аәӑӓ хһҳ зҙ ьъ сҫ чҷ жӝҗ
αά εέ ηή ιίϊΐ οό υύϋΰ ωώ σς اأإآءى ويؤ هة يئى كگ بپ جچ زژ فڤ קך מם נן פף צץ
हः कक़ गग़ जज़ डड़ ढढ़ फफ़ かが きぎ くぐ けげ こご さざ しじ すず せぜ そぞ ただ ちぢ つづっ てで とど はばぱ ひびぴ ふぶぷ へべぺ ほぼぽ"""
_RELATED = {entry[0]: entry[1:] for entry in _TABLE.split()}


def related(text):
    if text in _RELATED:
        return list(_RELATED[text])
    lower = text.lower()
    if len(text) == 1 and lower != text and lower in _RELATED:
        return [c.upper() for c in _RELATED[lower] if len(c.upper()) == 1 and c.upper() != c]
    return []
