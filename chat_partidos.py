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

TZ_BA    = ZoneInfo("America/Argentina/Buenos_Aires")
TODAY    = datetime.now(TZ_BA).date()
TODAY_ISO = TODAY.isoformat()

# ─────────────────────────────────────────────────────────────
# CSS
# ─────────────────────────────────────────────────────────────
st.markdown("""
<style>
.chat-header { font-size:1.6rem; font-weight:800; color:#e8000d; margin-bottom:.2rem; }
</style>
""", unsafe_allow_html=True)

# ─────────────────────────────────────────────────────────────
# SOFASCORE — helpers base
# ─────────────────────────────────────────────────────────────

HEADERS = {
    "Accept":          "application/json",
    "Accept-Language": "es-AR,es;q=0.9",
    "Origin":          "https://www.sofascore.com",
    "Referer":         "https://www.sofascore.com/",
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
}

def _get(url: str, timeout: int = 15) -> dict | None:
    """GET con manejo de errores. Retorna None si no es 200."""
    try:
        r = c_requests.get(url, impersonate="chrome120", headers=HEADERS, timeout=timeout)
        if r.status_code == 200:
            return r.json()
        return None          # 404, 429, etc. → None, no excepción
    except Exception:
        return None


# ── Búsqueda de equipo — robusta con múltiples intentos ──────

def _variantes(nombre: str) -> list[str]:
    """
    Genera variantes del nombre para mejorar la búsqueda.
    Ej: "Inter Miami" → ["Inter Miami", "Inter Miami CF", "Miami"]
        "Banfield"    → ["Banfield", "Club Atletico Banfield", "CA Banfield"]
    """
    nombre = nombre.strip()
    variantes = [nombre]

    # Separar palabras para probar nombre corto
    palabras = nombre.split()
    if len(palabras) > 1:
        variantes.append(palabras[0])        # primera palabra
        variantes.append(palabras[-1])       # última palabra

    # Alias conocidos hardcodeados
    alias = {
        "inter miami":          ["Inter Miami CF", "Miami"],
        "banfield":             ["CA Banfield", "Club Atletico Banfield"],
        "atletico de madrid":   ["Atlético Madrid", "Atletico Madrid"],
        "atletico madrid":      ["Atlético Madrid"],
        "man city":             ["Manchester City"],
        "man united":           ["Manchester United"],
        "psg":                  ["Paris Saint-Germain", "Paris SG"],
        "paris saint germain":  ["Paris Saint-Germain", "PSG"],
        "boca":                 ["Boca Juniors"],
        "river":                ["River Plate"],
        "racing":               ["Racing Club"],
        "newells":              ["Newell's Old Boys"],
        "newells old boys":     ["Newell's Old Boys"],
        "san lorenzo":          ["San Lorenzo"],
        "colon":                ["Colón"],
        "huracan":              ["Huracán"],
        "talleres":             ["Talleres"],
    }
    clave = nombre.lower().strip()
    if clave in alias:
        variantes = alias[clave] + variantes

    # Quitar duplicados manteniendo orden
    visto = set()
    out = []
    for v in variantes:
        if v.lower() not in visto:
            visto.add(v.lower())
            out.append(v)
    return out


def search_team(team_name: str) -> dict | None:
    """
    Busca un equipo de fútbol con múltiples estrategias.
    Retorna dict con {id, name, country} o None si no encuentra.
    """
    for query in _variantes(team_name):
        # Endpoint 1: multi-suggest
        data = _get(f"https://api.sofascore.com/api/v1/search/multi-suggest?q={query}")
        if data:
            hits = data.get("teams", {}).get("hits", [])
            for item in hits[:8]:
                e = item.get("entity", {})
                sport = e.get("sport", {}).get("slug", "football")
                if sport != "football":
                    continue
                return {
                    "id":      e.get("id"),
                    "name":    e.get("name", ""),
                    "country": e.get("country", {}).get("name", ""),
                }

        # Endpoint 2: search general (fallback)
        data2 = _get(f"https://api.sofascore.com/api/v1/search?q={query}&page=0")
        if data2:
            for item in data2.get("results", [])[:10]:
                if item.get("type") != "team":
                    continue
                e = item.get("entity", {})
                sport = e.get("sport", {}).get("slug", "football")
                if sport != "football":
                    continue
                return {
                    "id":      e.get("id"),
                    "name":    e.get("name", ""),
                    "country": e.get("country", {}).get("name", ""),
                }

    return None


def search_tournament(query: str) -> dict | None:
    """Busca una competencia/torneo. Retorna {id, name, country} o None."""
    for endpoint in [
        f"https://api.sofascore.com/api/v1/search/multi-suggest?q={query}",
        f"https://api.sofascore.com/api/v1/search?q={query}&page=0",
    ]:
        data = _get(endpoint)
        if not data:
            continue

        # multi-suggest
        hits = data.get("tournaments", {}).get("hits", [])
        for item in hits[:5]:
            e = item.get("entity", {})
            sport = e.get("sport", {}).get("slug", "football")
            if sport != "football":
                continue
            return {
                "id":      e.get("id"),
                "name":    e.get("name", ""),
                "country": e.get("category", {}).get("name", ""),
            }

        # search general
        for item in data.get("results", [])[:10]:
            if item.get("type") != "tournament":
                continue
            e = item.get("entity", {})
            sport = e.get("sport", {}).get("slug", "football")
            if sport != "football":
                continue
            return {
                "id":      e.get("id"),
                "name":    e.get("name", ""),
                "country": e.get("category", {}).get("name", ""),
            }

    return None


# ── Parser de evento ─────────────────────────────────────────

def _parse_event(ev: dict) -> dict | None:
    ts = ev.get("startTimestamp")
    if not ts:
        return None
    dt   = datetime.fromtimestamp(ts, ZoneInfo("UTC")).astimezone(TZ_BA)
    home = ev.get("homeTeam", {}).get("name", "")
    away = ev.get("awayTeam", {}).get("name", "")
    sh   = ev.get("homeScore", {}).get("current")
    sa   = ev.get("awayScore", {}).get("current")
    return {
        "id":          ev.get("id"),
        "date":        dt.date().isoformat(),
        "time":        dt.strftime("%H:%M"),
        "home":        home,
        "away":        away,
        "name":        f"{home} vs {away}",
        "score":       f"{sh}-{sa}" if sh is not None and sa is not None else None,
        "competition": ev.get("tournament", {}).get("name", ""),
        "category":    ev.get("tournament", {}).get("category", {}).get("name", ""),
        "status":      ev.get("status", {}).get("type", "notstarted"),
        "round":       (ev.get("roundInfo") or {}).get("round"),
    }


# ── Próximos partidos de un equipo ───────────────────────────

def team_next_events(team_id: int, n: int = 10) -> list[dict]:
    """
    Trae los próximos partidos de un equipo.
    El endpoint devuelve 404 cuando no hay más páginas — eso es normal, no un error.
    """
    events = []
    for page in range(4):
        data = _get(f"https://api.sofascore.com/api/v1/team/{team_id}/events/next/{page}")
        if data is None:
            # 404 = no hay más eventos en esta página → salir limpiamente
            break
        for ev in data.get("events", []):
            parsed = _parse_event(ev)
            if parsed and parsed["date"] >= TODAY_ISO:
                events.append(parsed)
        if len(events) >= n:
            break
    return sorted(events, key=lambda x: (x["date"], x["time"]))[:n]


# ── Próximos partidos de un torneo ───────────────────────────

def _get_season(tournament_id: int) -> int | None:
    data = _get(f"https://api.sofascore.com/api/v1/tournament/{tournament_id}/seasons")
    if data and data.get("seasons"):
        return data["seasons"][0]["id"]
    return None

def tournament_next_events(tournament_id: int, n: int = 20) -> list[dict]:
    season_id = _get_season(tournament_id)
    if not season_id:
        return []
    events = []
    for page in range(5):
        data = _get(
            f"https://api.sofascore.com/api/v1/tournament/{tournament_id}"
            f"/season/{season_id}/events/next/{page}"
        )
        if data is None:
            break
        batch = data.get("events", [])
        if not batch:
            break
        for ev in batch:
            parsed = _parse_event(ev)
            if parsed and parsed["date"] >= TODAY_ISO:
                events.append(parsed)
        if len(events) >= n:
            break
    return sorted(events, key=lambda x: (x["date"], x["time"]))[:n]


# ── Eventos por fecha (para búsquedas generales) ─────────────

def events_by_date(date_iso: str, sport: str = "football") -> list[dict]:
    data = _get(f"https://api.sofascore.com/api/v1/sport/{sport}/scheduled-events/{date_iso}")
    if not data:
        return []
    events = []
    for ev in data.get("events", []):
        parsed = _parse_event(ev)
        if parsed and parsed["status"] != "finished":
            events.append(parsed)
    return events

def events_next_days(sport: str = "football", days: int = 7) -> list[dict]:
    events = []
    for delta in range(days + 1):
        d = (TODAY + timedelta(days=delta)).isoformat()
        events.extend(events_by_date(d, sport))
    return events


# ─────────────────────────────────────────────────────────────
# CLAUDE — inteligencia
# ─────────────────────────────────────────────────────────────

SYSTEM_PROMPT = f"""Sos un asistente deportivo que interpreta preguntas y decide qué buscar en SofaScore.
Hoy es {TODAY.strftime('%d/%m/%Y')} (Buenos Aires, Argentina).

Respondé SOLO con JSON válido, sin texto ni markdown:
{{
  "intent": "team" | "tournament" | "sport",
  "query": "nombre exacto del equipo, competencia o deporte",
  "sport": "football" | "basketball" | "motorsport" | "tennis" | "hockey",
  "days_ahead": 7,
  "filters": {{
    "team_keywords": [],
    "competition_keywords": []
  }}
}}

REGLAS:
- Pregunta por equipo → intent "team", query = nombre del equipo en español o inglés según corresponda
- Pregunta por liga/copa/torneo → intent "tournament", query = nombre de la competencia
- Pregunta general por deporte o fecha → intent "sport"
- Para equipos argentinos usá el nombre completo: "Banfield" → "Banfield", "Racing" → "Racing Club"
- Para equipos de MLS: "Inter Miami" → "Inter Miami CF"
- days_ahead default 7, máximo 30
- SOLO JSON, nada más
"""

RESPONSE_SYSTEM = f"""Sos un asistente deportivo que informa sobre próximos partidos.
Hoy es {TODAY.strftime('%d/%m/%Y')} (Buenos Aires, Argentina).

Respondés en español rioplatense, claro y organizado.
Si hay muchos partidos, agrupalos por fecha o competencia.
Usá formato de fecha amigable: "hoy", "mañana", "el sábado 5/4", etc.
Todos los horarios ya están en hora Argentina.
Si no hay partidos, decilo claramente y sugerí qué consultar.
"""


def parse_intent(user_msg: str, cliente: anthropic.Anthropic) -> dict:
    try:
        r = cliente.messages.create(
            model="claude-opus-4-5",
            max_tokens=300,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": user_msg}],
        )
        raw = re.sub(r"^```[a-z]*\n?|```$", "", r.content[0].text.strip()).strip()
        return json.loads(raw)
    except Exception:
        return {
            "intent": "sport",
            "query":  user_msg,
            "sport":  "football",
            "days_ahead": 7,
            "filters": {},
        }


def buscar_eventos(intent_data: dict) -> tuple[list[dict], str]:
    """
    Ejecuta la búsqueda según la intención.
    Retorna (lista de eventos, mensaje de estado para mostrar al usuario).
    """
    intent    = intent_data.get("intent", "sport")
    query     = intent_data.get("query", "")
    sport     = intent_data.get("sport", "football")
    days      = min(int(intent_data.get("days_ahead") or 7), 30)
    filters   = intent_data.get("filters") or {}

    # ── Búsqueda por equipo ──────────────────────────────────
    if intent == "team" and query:
        team = search_team(query)

        if team:
            eventos = team_next_events(team["id"], n=15)
            status  = f"🔍 **{team['name']}** ({team['country']})"
            if not eventos:
                status += " · Sin próximos partidos registrados"
            return eventos, status

        # Equipo no encontrado → fallback: buscar en agenda general filtrando por nombre
        kws = [w.lower() for w in (filters.get("team_keywords") or []) or query.lower().split()]
        raw = events_next_days(sport, days)
        eventos = [
            e for e in raw
            if any(k in e["home"].lower() or k in e["away"].lower() for k in kws)
        ]
        status = f"⚠️ No encontré '{query}' directamente — mostrando resultados de agenda general"
        return eventos, status

    # ── Búsqueda por torneo ──────────────────────────────────
    if intent == "tournament" and query:
        tourn = search_tournament(query)

        if tourn:
            eventos = tournament_next_events(tourn["id"], n=20)
            status  = f"🏆 **{tourn['name']}** ({tourn['country']})"
            if not eventos:
                status += " · Sin próximos partidos registrados"
            return eventos, status

        # Torneo no encontrado → filtrar agenda general por nombre de competencia
        kws = [w.lower() for w in (filters.get("competition_keywords") or [query.lower()])]
        raw = events_next_days(sport, days)
        eventos = [
            e for e in raw
            if any(k in e["competition"].lower() for k in kws)
        ]
        status = f"⚠️ No encontré la competencia '{query}' — buscando en agenda general"
        return eventos, status

    # ── Búsqueda general por deporte / fecha ─────────────────
    eventos = events_next_days(sport, days)
    status  = f"📅 Próximos {days} días · {sport}"
    return eventos, status


def generate_response(
    user_msg: str,
    events: list[dict],
    status: str,
    history: list[dict],
    cliente: anthropic.Anthropic,
) -> str:
    if not events:
        data_str = "No se encontraron partidos próximos para esta consulta."
    else:
        data_str = json.dumps(
            [{
                "fecha":       e["date"],
                "hora":        e["time"],
                "partido":     e["name"],
                "competencia": e["competition"],
                "pais":        e.get("category", ""),
                "ronda":       e.get("round"),
            } for e in events[:50]],
            ensure_ascii=False, indent=2,
        )

    messages = history[-12:] + [{
        "role":    "user",
        "content": (
            f"Pregunta: {user_msg}\n"
            f"Fuente encontrada: {status}\n\n"
            f"Datos (hoy es {TODAY_ISO}):\n{data_str}"
        ),
    }]

    try:
        r = cliente.messages.create(
            model="claude-opus-4-5",
            max_tokens=1200,
            system=RESPONSE_SYSTEM,
            messages=messages,
        )
        return r.content[0].text.strip()
    except Exception as e:
        return f"Error al generar respuesta: {e}"


# ─────────────────────────────────────────────────────────────
# UI
# ─────────────────────────────────────────────────────────────

st.markdown('<div class="chat-header">⚽ Chat de Partidos</div>', unsafe_allow_html=True)
st.caption(
    f"Consultá próximos partidos en tiempo real · "
    f"Hoy: **{TODAY.strftime('%d/%m/%Y')}** (Buenos Aires)"
)

# API Key
_secret_key = ""
try:
    _secret_key = st.secrets.get("ANTHROPIC_API_KEY", "")
except Exception:
    pass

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
        )
        api_key = raw_key.strip() if raw_key else ""
        if api_key:
            if api_key.startswith("sk-ant-"):
                st.success("✅ Key válida", icon="✅")
            else:
                st.error("⚠️ Las keys empiezan con sk-ant-")

    st.divider()
    st.markdown("### 💡 Ejemplos")
    ejemplos = [
        "¿Cuándo juega River?",
        "Próximos partidos de Boca",
        "Partidos de Banfield",
        "Inter Miami próximos partidos",
        "Champions League esta semana",
        "Liga Profesional Argentina",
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
        st.session_state["claude_history"] = []
        st.rerun()

# Estado
if "messages" not in st.session_state:
    st.session_state["messages"] = []
if "claude_history" not in st.session_state:
    st.session_state["claude_history"] = []

# Historial
for msg in st.session_state["messages"]:
    with st.chat_message(msg["role"]):
        st.markdown(msg["content"])

# Input
preset     = st.session_state.pop("preset_msg", None)
user_input = st.chat_input("Preguntá sobre próximos partidos...")
if preset:
    user_input = preset

if user_input:
    if not api_key or not api_key.startswith("sk-ant-"):
        st.error("⚠️ Ingresá tu API Key de Anthropic en el panel izquierdo.")
        st.stop()

    st.session_state["messages"].append({"role": "user", "content": user_input})
    with st.chat_message("user"):
        st.markdown(user_input)

    with st.chat_message("assistant"):
        with st.spinner("🔍 Consultando SofaScore..."):
            cliente     = anthropic.Anthropic(api_key=api_key)
            intent_data = parse_intent(user_input, cliente)
            events, status = buscar_eventos(intent_data)
            st.caption(status)

            response = generate_response(
                user_input, events, status,
                st.session_state["claude_history"],
                cliente,
            )

        st.markdown(response)

    st.session_state["messages"].append({"role": "assistant", "content": response})
    st.session_state["claude_history"] += [
        {"role": "user",      "content": user_input},
        {"role": "assistant", "content": response},
    ]
    # Mantener últimos 10 turnos
    if len(st.session_state["claude_history"]) > 20:
        st.session_state["claude_history"] = st.session_state["claude_history"][-20:]
