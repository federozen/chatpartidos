"""
chat_partidos.py  –  Chat conversacional sobre próximos partidos (SofaScore)
Ejecutar:  streamlit run chat_partidos.py
"""

import streamlit as st
import json, re, unicodedata
from curl_cffi import requests as c_requests
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import anthropic

# ─────────────────────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="Chat de Partidos ⚽",
    page_icon="⚽",
    layout="centered",
)

TZ_BA   = ZoneInfo("America/Argentina/Buenos_Aires")
NOW_BA  = datetime.now(TZ_BA)
TODAY   = NOW_BA.date()

SPORTS = ["football", "basketball", "motorsport", "tennis", "hockey"]

# ─────────────────────────────────────────────────────────────
# CSS
# ─────────────────────────────────────────────────────────────
st.markdown("""
<style>
.chat-header { font-size:1.6rem; font-weight:800; color:#e8000d; margin-bottom:.2rem; }
.badge {
    display:inline-block; padding:.15rem .5rem; border-radius:4px;
    font-size:.72rem; font-weight:700; margin:.1rem;
    background:#f0fdf4; color:#166534; border:1px solid #86efac;
}
.partido-card {
    border-left:4px solid #e8000d;
    background:rgba(232,0,13,.04);
    border-radius:6px;
    padding:.6rem 1rem;
    margin:.35rem 0;
    font-size:.9rem;
}
</style>
""", unsafe_allow_html=True)

# ─────────────────────────────────────────────────────────────
# SOFASCORE — funciones de scraping
# ─────────────────────────────────────────────────────────────

def fetch_events_by_date(date_iso: str, sport: str) -> list[dict]:
    """Trae todos los eventos de un deporte en una fecha dada."""
    url = f"https://api.sofascore.com/api/v1/sport/{sport}/scheduled-events/{date_iso}"
    try:
        r = c_requests.get(url, impersonate="chrome120", timeout=15)
        if r.status_code != 200:
            return []
        raw = r.json().get("events", [])
        events = []
        for ev in raw:
            ts = ev.get("startTimestamp")
            if not ts:
                continue
            dt = datetime.fromtimestamp(ts, ZoneInfo("UTC")).astimezone(TZ_BA)
            # Filtrar partidos ya terminados
            status_type = ev.get("status", {}).get("type", "")
            if status_type in ("finished",):
                continue
            cat  = ev.get("tournament", {}).get("category", {}).get("name", "")
            country = ev.get("tournament", {}).get("category", {}).get("country", {}).get("name", "")
            liga = ev.get("tournament", {}).get("name", "")
            e1   = ev.get("homeTeam", {}).get("name", "")
            e2   = ev.get("awayTeam", {}).get("name", "")
            name = f"{e1} vs {e2}" if (e1 and e2) else ev.get("name", "Sin nombre")
            events.append({
                "id":          ev.get("id"),
                "sport":       sport,
                "date":        dt.date().isoformat(),
                "time":        dt.strftime("%H:%M"),
                "name":        name,
                "home":        e1,
                "away":        e2,
                "competition": liga,
                "category":    cat,
                "country":     country,
                "status":      status_type,
                "slug":        ev.get("tournament", {}).get("slug", ""),
            })
        return events
    except Exception as e:
        return []


def fetch_team_events(team_id: int, pages: int = 2) -> list[dict]:
    """Próximos partidos de un equipo específico."""
    events = []
    for page in range(0, pages):
        url = f"https://api.sofascore.com/api/v1/team/{team_id}/events/next/{page}"
        try:
            r = c_requests.get(url, impersonate="chrome120", timeout=15)
            if r.status_code != 200:
                break
            for ev in r.json().get("events", []):
                ts = ev.get("startTimestamp")
                if not ts:
                    continue
                dt = datetime.fromtimestamp(ts, ZoneInfo("UTC")).astimezone(TZ_BA)
                if dt.date() < TODAY:
                    continue
                cat  = ev.get("tournament", {}).get("category", {}).get("name", "")
                liga = ev.get("tournament", {}).get("name", "")
                e1   = ev.get("homeTeam", {}).get("name", "")
                e2   = ev.get("awayTeam", {}).get("name", "")
                events.append({
                    "id":          ev.get("id"),
                    "sport":       "football",
                    "date":        dt.date().isoformat(),
                    "time":        dt.strftime("%H:%M"),
                    "name":        f"{e1} vs {e2}",
                    "home":        e1,
                    "away":        e2,
                    "competition": liga,
                    "category":    cat,
                    "country":     cat,
                    "status":      ev.get("status", {}).get("type", ""),
                })
        except:
            break
    return events


def search_team(team_name: str) -> list[dict]:
    """Busca un equipo por nombre y retorna los primeros resultados."""
    url = f"https://api.sofascore.com/api/v1/search/multi-suggest?q={team_name}"
    try:
        r = c_requests.get(url, impersonate="chrome120", timeout=10)
        results = []
        data = r.json()
        # equipos
        for item in data.get("teams", {}).get("hits", [])[:5]:
            t = item.get("entity", {})
            results.append({
                "type":    "team",
                "id":      t.get("id"),
                "name":    t.get("name", ""),
                "country": t.get("country", {}).get("name", ""),
                "sport":   t.get("sport", {}).get("slug", "football"),
            })
        # competencias
        for item in data.get("tournaments", {}).get("hits", [])[:3]:
            t = item.get("entity", {})
            results.append({
                "type":    "tournament",
                "id":      t.get("id"),
                "name":    t.get("name", ""),
                "country": t.get("category", {}).get("name", ""),
                "sport":   t.get("sport", {}).get("slug", "football"),
            })
        return results
    except:
        return []


def fetch_tournament_events(tournament_id: int, season_id: int = None) -> list[dict]:
    """Próximos eventos de una competencia."""
    # Primero intentamos buscar la temporada actual
    if not season_id:
        url_t = f"https://api.sofascore.com/api/v1/tournament/{tournament_id}/seasons"
        try:
            r = c_requests.get(url_t, impersonate="chrome120", timeout=10)
            seasons = r.json().get("seasons", [])
            if seasons:
                season_id = seasons[0]["id"]
        except:
            pass
    if not season_id:
        return []

    events = []
    for page in range(0, 3):
        url = f"https://api.sofascore.com/api/v1/tournament/{tournament_id}/season/{season_id}/events/next/{page}"
        try:
            r = c_requests.get(url, impersonate="chrome120", timeout=15)
            if r.status_code != 200:
                break
            batch = r.json().get("events", [])
            if not batch:
                break
            for ev in batch:
                ts = ev.get("startTimestamp")
                if not ts:
                    continue
                dt = datetime.fromtimestamp(ts, ZoneInfo("UTC")).astimezone(TZ_BA)
                if dt.date() < TODAY:
                    continue
                cat  = ev.get("tournament", {}).get("category", {}).get("name", "")
                liga = ev.get("tournament", {}).get("name", "")
                e1   = ev.get("homeTeam", {}).get("name", "")
                e2   = ev.get("awayTeam", {}).get("name", "")
                events.append({
                    "id":          ev.get("id"),
                    "sport":       "football",
                    "date":        dt.date().isoformat(),
                    "time":        dt.strftime("%H:%M"),
                    "name":        f"{e1} vs {e2}",
                    "home":        e1,
                    "away":        e2,
                    "competition": liga,
                    "category":    cat,
                    "country":     cat,
                    "status":      ev.get("status", {}).get("type", ""),
                })
        except:
            break
    return events


def fetch_by_dates(sport: str, days_ahead: int = 7) -> list[dict]:
    """Trae eventos de los próximos N días para un deporte."""
    events = []
    for delta in range(0, days_ahead + 1):
        d = (TODAY + timedelta(days=delta)).isoformat()
        events.extend(fetch_events_by_date(d, sport))
    return events


# ─────────────────────────────────────────────────────────────
# CLAUDE — interpreta la pregunta y genera respuesta
# ─────────────────────────────────────────────────────────────

SYSTEM_PROMPT = f"""Sos un asistente deportivo experto que responde preguntas sobre próximos partidos y eventos deportivos.
Hoy es {TODAY.strftime('%A %d de %B de %Y')} (zona horaria: Buenos Aires, Argentina).

Tenés acceso a datos en tiempo real de SofaScore. Tu tarea:

1. Interpretar la pregunta del usuario para decidir qué buscar.
2. Retornar un JSON con la estrategia de búsqueda, siguiendo EXACTAMENTE este formato:

{{
  "intent": "team" | "tournament" | "sport" | "date",
  "query": "nombre del equipo o competencia a buscar",
  "sport": "football" | "basketball" | "motorsport" | "tennis" | "hockey",
  "days_ahead": 7,
  "filters": {{
    "team_keywords": ["river", "plate"],
    "competition_keywords": ["libertadores"],
    "date_from": "YYYY-MM-DD",
    "date_to": "YYYY-MM-DD"
  }}
}}

REGLAS:
- Si pregunta por un equipo específico (River, Boca, Barcelona, etc.) → intent: "team"
- Si pregunta por una competencia (Champions, Libertadores, Premier, etc.) → intent: "tournament"  
- Si pregunta por un deporte o fecha general → intent: "sport"
- days_ahead: cuántos días hacia adelante buscar (default 7, max 30)
- Siempre respondé SOLO el JSON, sin texto adicional, sin markdown.
"""

RESPONSE_SYSTEM = f"""Sos un asistente deportivo que informa sobre próximos partidos de manera conversacional y amigable.
Hoy es {TODAY.strftime('%A %d de %B de %Y')} (Buenos Aires, Argentina). 
Solo mencioná partidos con fecha posterior o igual a hoy ({TODAY.isoformat()}).

Recibís datos de partidos de SofaScore y respondés en español rioplatense, de manera clara, 
directa y bien organizada. Si hay muchos partidos, agrupá por fecha o competencia.
Usá emojis con moderación para hacer la respuesta más visual.
Si no hay partidos relevantes, decilo claramente y sugerí alternativas.

Formato de fecha amigable: "hoy", "mañana", "el sábado 5/4", etc.
Horarios siempre en hora Argentina (Buenos Aires).
"""


def parse_intent(user_msg: str, cliente: anthropic.Anthropic) -> dict:
    """Claude interpreta la pregunta y devuelve un JSON de intención."""
    try:
        r = cliente.messages.create(
            model="claude-opus-4-5",
            max_tokens=300,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_msg}],
        )
        raw = r.content[0].text.strip()
        raw = re.sub(r"^```[a-z]*\n?", "", raw)
        raw = re.sub(r"```$", "", raw).strip()
        return json.loads(raw)
    except Exception as e:
        return {"intent": "sport", "sport": "football", "days_ahead": 7, "query": user_msg, "filters": {}}


def generate_response(user_msg: str, events: list[dict], cliente: anthropic.Anthropic) -> str:
    """Claude genera una respuesta conversacional con los datos de partidos."""
    if not events:
        data_str = "No se encontraron partidos para esta consulta."
    else:
        # Limitar a 60 eventos para no saturar el contexto
        events_clean = []
        for e in events[:60]:
            events_clean.append({
                "fecha": e["date"],
                "hora":  e["time"],
                "partido": e["name"],
                "competencia": e["competition"],
                "pais": e.get("country", ""),
            })
        data_str = json.dumps(events_clean, ensure_ascii=False, indent=2)

    prompt = (
        f"El usuario preguntó: '{user_msg}'\n\n"
        f"Datos de SofaScore (hoy es {TODAY.isoformat()}):\n{data_str}\n\n"
        "Respondé de manera conversacional y útil."
    )

    try:
        r = cliente.messages.create(
            model="claude-opus-4-5",
            max_tokens=1200,
            system=RESPONSE_SYSTEM,
            messages=[{"role": "user", "content": prompt}],
        )
        return r.content[0].text.strip()
    except Exception as e:
        return f"Error generando respuesta: {e}"


def buscar_eventos(intent_data: dict) -> list[dict]:
    """Ejecuta la búsqueda en SofaScore según la intención parseada."""
    intent   = intent_data.get("intent", "sport")
    query    = intent_data.get("query", "")
    sport    = intent_data.get("sport", "football")
    days     = min(int(intent_data.get("days_ahead", 7)), 30)
    filters  = intent_data.get("filters", {})
    date_from = filters.get("date_from", TODAY.isoformat())
    date_to   = filters.get("date_to", (TODAY + timedelta(days=days)).isoformat())

    events = []

    if intent == "team" and query:
        results = search_team(query)
        teams = [r for r in results if r["type"] == "team"]
        if teams:
            best = teams[0]
            st.session_state["last_search_info"] = f"🔍 Equipo encontrado: **{best['name']}** ({best['country']})"
            events = fetch_team_events(best["id"], pages=3)
        else:
            # Fallback: buscar en partidos generales filtrando por nombre
            st.session_state["last_search_info"] = f"⚠️ No se encontró el equipo '{query}' directamente. Buscando en agenda general..."
            raw = fetch_by_dates(sport, days)
            kws = [w.lower() for w in filters.get("team_keywords", [query.lower()])]
            events = [e for e in raw if any(k in e["name"].lower() for k in kws)]

    elif intent == "tournament" and query:
        results = search_team(query)  # reutilizamos search_team que también devuelve torneos
        tournaments = [r for r in results if r["type"] == "tournament"]
        if tournaments:
            best = tournaments[0]
            st.session_state["last_search_info"] = f"🏆 Competencia: **{best['name']}** ({best['country']})"
            events = fetch_tournament_events(best["id"])
        else:
            st.session_state["last_search_info"] = f"⚠️ No encontré la competencia '{query}'. Buscando en agenda general..."
            raw = fetch_by_dates(sport, days)
            kws = [w.lower() for w in filters.get("competition_keywords", [query.lower()])]
            events = [e for e in raw if any(k in e["competition"].lower() for k in kws)]

    else:
        # Por deporte o fecha general
        st.session_state["last_search_info"] = f"📅 Buscando partidos de {sport} para los próximos {days} días..."
        events = fetch_by_dates(sport, days)

    # Filtrar por rango de fechas
    events = [e for e in events if date_from <= e["date"] <= date_to]
    # Ordenar por fecha y hora
    events.sort(key=lambda x: (x["date"], x["time"]))
    return events


# ─────────────────────────────────────────────────────────────
# UI
# ─────────────────────────────────────────────────────────────

st.markdown('<div class="chat-header">⚽ Chat de Partidos</div>', unsafe_allow_html=True)
st.caption(f"Consultá próximos partidos en tiempo real · Hoy: **{TODAY.strftime('%A %d/%m/%Y')}** (Buenos Aires)")

# ─── API Key: primero busca en Streamlit Secrets, si no pide al usuario ───────
_secret_key = st.secrets.get("ANTHROPIC_API_KEY", "") if hasattr(st, "secrets") else ""

# Sidebar — API key
with st.sidebar:
    st.markdown("### ⚙️ Configuración")
    if _secret_key:
        api_key = _secret_key
        st.success("🔑 API Key cargada desde secrets", icon="✅")
    else:
        raw_key = st.text_input(
            "🔑 API Key de Anthropic",
            type="password",
            placeholder="sk-ant-api03-...",
            help="Obtenela en console.anthropic.com → API Keys",
        )
        api_key = raw_key.strip() if raw_key else ""
        if api_key:
            if api_key.startswith("sk-ant-"):
                st.success("✅ Key válida", icon="✅")
            else:
                st.error("⚠️ Las keys empiezan con sk-ant-")

    st.divider()
    st.markdown("### 💡 Ejemplos de consultas")
    ejemplos = [
        "¿Cuándo juega River?",
        "Próximos partidos de Boca",
        "Champions League esta semana",
        "Partidos de la Liga Profesional hoy",
        "¿Cuándo juega Barcelona?",
        "Libertadores próxima fecha",
        "F1 este fin de semana",
        "NBA esta semana",
    ]
    for e in ejemplos:
        if st.button(e, key=f"ej_{e}", use_container_width=True):
            st.session_state["preset_msg"] = e

    st.divider()
    if st.button("🗑️ Limpiar chat", use_container_width=True):
        st.session_state["messages"] = []
        st.session_state.pop("last_search_info", None)
        st.rerun()

# Inicializar estado
if "messages" not in st.session_state:
    st.session_state["messages"] = []

# Mostrar historial
for msg in st.session_state["messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# Input de chat
preset = st.session_state.pop("preset_msg", None)
user_input = st.chat_input("Preguntá sobre próximos partidos...")

if preset:
    user_input = preset

if user_input:
    if not api_key or not api_key.startswith("sk-ant-"):
        st.error("⚠️ Ingresá tu API Key de Anthropic en el panel izquierdo para continuar.")
        st.stop()

    # Mostrar mensaje del usuario
    st.session_state["messages"].append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)

    # Respuesta del asistente
    with st.chat_message("assistant"):
        with st.spinner("🔍 Consultando SofaScore..."):
            cliente = anthropic.Anthropic(api_key=api_key)

            # 1. Parsear intención
            intent_data = parse_intent(user_input, cliente)

            # 2. Buscar eventos
            events = buscar_eventos(intent_data)

            # Mostrar info de búsqueda (debug amigable)
            info = st.session_state.get("last_search_info", "")
            if info:
                st.caption(info)

            # 3. Generar respuesta
            response = generate_response(user_input, events, cliente)

        st.markdown(response)
        st.session_state["messages"].append({"role": "assistant", "content": response})
