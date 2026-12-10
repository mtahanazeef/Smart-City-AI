/* English <-> Urdu for the fixed interface text (menus, labels, headings, buttons, weekday and weather names).
   Results the AI computes (numbers, city names, route lists, long explanations) stay in English.
   Method: exact-match replacement of text nodes, kept reversible, re-applied when the page redraws. */
(function () {
  const UR = {
    "Smart City AI": "سمارٹ سٹی اے آئی",
    "Overview": "جائزہ", "Route planner": "راستہ پلانر", "Signal control": "سگنل کنٹرول", "Forecast": "پیش گوئی",
    "Vision": "بصری شناخت", "Robot": "روبوٹ", "Data science": "ڈیٹا سائنس", "Learning": "سیکھنا", "About": "تعارف",
    "Average traffic by hour": "گھنٹے کے لحاظ سے اوسط ٹریفک", "How accurate are the AI models?": "اے آئی ماڈل کتنے درست ہیں؟",
    "When is traffic worst?": "ٹریفک سب سے زیادہ کب ہوتی ہے؟", "Real Pakistani traffic counts": "پاکستان کی حقیقی ٹریفک گنتی",
    "Plan a trip": "سفر کا منصوبہ", "From": "روانگی", "To": "منزل", "Search algorithm": "تلاش کا طریقہ", "Day": "دن", "Weather": "موسم",
    "Hour of day:": "دن کا وقت:", "Emergency vehicle (siren)": "ایمرجنسی گاڑی (سائرن)", "Ramadan timings": "رمضان کے اوقات",
    "Reopen all roads": "تمام سڑکیں کھولیں", "Delivery tour": "ڈیلیوری ٹور", "Plan delivery tour": "ڈیلیوری ٹور بنائیں",
    "Compare algorithms on this trip": "اس سفر پر طریقوں کا موازنہ", "Reset view": "نقشہ دوبارہ ترتیب دیں",
    "free flowing": "رواں", "slow": "سست", "congested": "رش", "chosen route": "منتخب راستہ", "closed road": "بند سڑک", "city delay now": "شہر میں تاخیر",
    "Intersection sensors": "چوراہے کے سینسر", "Quiet": "پرسکون", "Normal": "عام", "Rush hour": "رش کا وقت",
    "Ambulance detected": "ایمبولینس موجود ہے", "Accident reported": "حادثے کی اطلاع", "Big event nearby": "قریب کوئی بڑا پروگرام",
    "Decision": "فیصلہ", "Fuzzy reasoning": "فزی استدلال", "Expert-system alerts": "ماہر نظام کے انتباہات",
    "Neural-network traffic forecast": "نیورل نیٹ ورک ٹریفک پیش گوئی",
    "Reinforcement learning: a signal that learns": "کمک سے سیکھنا: خود سیکھنے والا سگنل", "What it learned": "اس نے کیا سیکھا",
    "Vehicle detection": "گاڑیوں کی شناخت", "Sample images": "نمونہ تصاویر", "Or upload a photo": "یا اپنی تصویر اپ لوڈ کریں",
    "Autonomous emergency robot": "خودکار ایمرجنسی روبوٹ", "New random scenario": "نیا اتفاقی منظر", "Replay": "دوبارہ چلائیں",
    "How it works": "یہ کیسے کام کرتا ہے", "Honest limits": "ایمانداری سے حدود",
    "Best time to leave": "روانگی کا بہترین وقت", "Copy trip summary": "سفر کا خلاصہ کاپی کریں", "Send on WhatsApp": "واٹس ایپ پر بھیجیں",
    "Copy link": "لنک کاپی کریں", "Use today & now": "آج اور ابھی کا وقت استعمال کریں",
    "Travel time for this trip if you set off at each hour (model estimate for the chosen day and weather)": "اس سفر کا وقت اگر آپ ہر گھنٹے روانہ ہوں (منتخب دن اور موسم کے لیے ماڈل کا اندازہ)",
    "Monday": "پیر", "Tuesday": "منگل", "Wednesday": "بدھ", "Thursday": "جمعرات", "Friday": "جمعہ", "Saturday": "ہفتہ", "Sunday": "اتوار",
    "Clear": "صاف", "Cloudy": "ابر آلود", "Rain": "بارش", "Snow": "برفباری", "Fog": "دھند", "Monsoon": "مون سون",
    "Low": "کم", "Medium": "درمیانی", "High": "زیادہ",
    "Loading...": "لوڈ ہو رہا ہے...",
    "Accurate mode (tiles + flip: finds small / far vehicles, 4-8x slower)": "درست موڈ (چھوٹی/دور گاڑیاں تلاش کرتا ہے، 4 سے 8 گنا سست)",
    "Your image is processed on this server and not stored.": "آپ کی تصویر اسی سرور پر پروسیس ہوتی ہے اور محفوظ نہیں کی جاتی۔",
    "Click a road on the map to close it (flood / accident / roadworks). Click again to reopen.": "سڑک بند کرنے کے لیے نقشے پر اس پر کلک کریں (سیلاب / حادثہ / تعمیراتی کام)۔ دوبارہ کلک کر کے کھولیں۔",
    "Add up to 6 cities; the AI finds the quickest loop starting from \"From\".": "زیادہ سے زیادہ 6 شہر شامل کریں؛ اے آئی روانگی کے شہر سے تیز ترین چکر ڈھونڈتا ہے۔",
    "Override current volume:": "موجودہ ٹریفک خود طے کریں:",
    "Vehicles in queue:": "قطار میں گاڑیاں:", "Road density %:": "سڑک کی کثافت %:", "Waiting time (s):": "انتظار کا وقت (سیکنڈ):", "Hour:": "وقت:",
    "Real OpenStreetMap: scroll to zoom, drag to pan": "اصل OpenStreetMap: زوم کے لیے سکرول، حرکت کے لیے گھسیٹیں",
    "Degree to which each reading belongs to each fuzzy set": "ہر ریڈنگ ہر فزی سیٹ میں کس حد تک شامل ہے",
    "Rules fired, with certainty factors": "فعال قواعد، یقین کے عوامل کے ساتھ",
    "Held-out test accuracy at predicting Low / Medium / High traffic": "کم / درمیانی / زیادہ ٹریفک کی پیش گوئی میں ٹیسٹ درستگی",
    "Average vehicles per hour by day and hour": "دن اور گھنٹے کے لحاظ سے اوسط گاڑیاں فی گھنٹہ",
  };
  const EN = {}; Object.entries(UR).forEach(([k, v]) => EN[v] = k);
  let lang = "en", busy = false, mo = null;

  function walk(root) {
    const w = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, null);
    const nodes = []; while (w.nextNode()) nodes.push(w.currentNode);
    nodes.forEach(n => {
      const par = n.parentNode && n.parentNode.nodeName; if (par === "SCRIPT" || par === "STYLE") return;
      const t = n.nodeValue.trim(); if (!t) return;
      const to = lang === "ur" ? UR[t] : EN[t];
      if (to) n.nodeValue = n.nodeValue.replace(t, to);
    });
  }
  function apply(root) { if (busy) return; busy = true; try { walk(root || document.body); } finally { busy = false; } }

  function setLang(l, save) {
    lang = l;
    document.documentElement.lang = l; document.documentElement.dir = l === "ur" ? "rtl" : "ltr";
    const b = document.getElementById("langBtn"); if (b) b.textContent = l === "ur" ? "English" : "اردو";
    apply(document.body);
    if (save) { try { localStorage.setItem("lang", l); } catch (e) {} }
  }
  window.I18N = {setLang, get lang() { return lang; }, apply};

  document.addEventListener("DOMContentLoaded", () => {
    let saved = null; try { saved = localStorage.getItem("lang"); } catch (e) {}
    const b = document.getElementById("langBtn");
    if (b) b.onclick = () => setLang(lang === "ur" ? "en" : "ur", true);
    mo = new MutationObserver(ms => { if (lang === "ur" && !busy) ms.forEach(m => m.addedNodes.forEach(n => { busy = true; try { n.nodeType === 3 ? (UR[n.nodeValue.trim()] && (n.nodeValue = n.nodeValue.replace(n.nodeValue.trim(), UR[n.nodeValue.trim()]))) : n.nodeType === 1 && walk(n); } finally { busy = false; } })); });
    mo.observe(document.body, {childList: true, subtree: true});
    if (saved === "ur") setLang("ur");
  });
})();
