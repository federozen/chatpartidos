# ⚽ Chat de Partidos

Chat conversacional para consultar próximos partidos deportivos en tiempo real, usando **SofaScore** como fuente de datos y **Claude (Anthropic)** para interpretar las preguntas y generar respuestas.

## ¿Qué hace?

- Consultás en lenguaje natural: *"¿Cuándo juega River?"*, *"Libertadores esta semana"*, *"F1 este fin de semana"*
- Busca en SofaScore en tiempo real (sin API key propia, usa la API pública)
- Filtra automáticamente partidos ya jugados según la fecha/hora de Buenos Aires
- Responde de manera conversacional en español rioplatense

## Demo

Desplegado en Streamlit Cloud → *(agregá el link acá una vez que lo subas)*

---

## Instalación local

```bash
git clone https://github.com/TU_USUARIO/chat-partidos.git
cd chat-partidos
pip install -r requirements.txt
streamlit run chat_partidos.py
```

Necesitás una **API Key de Anthropic** ([conseguila acá](https://console.anthropic.com/)).  
La ingresás en el panel lateral de la app al correrla.

---

## Deploy en Streamlit Cloud (gratis)

1. Subí este repo a GitHub (público o privado).
2. Entrá a [share.streamlit.io](https://share.streamlit.io) y conectá tu cuenta de GitHub.
3. Creá una nueva app apuntando a este repo y al archivo `chat_partidos.py`.
4. En **Settings → Secrets** agregá tu API key:

```toml
ANTHROPIC_API_KEY = "sk-ant-api03-..."
```

5. La app la leerá automáticamente desde los secrets (ver nota abajo).

> **Nota:** Si usás Streamlit Cloud con secrets, reemplazá en `chat_partidos.py` la línea donde se inicializa el cliente por:
> ```python
> api_key = st.secrets.get("ANTHROPIC_API_KEY", "")
> ```
> y eliminá el text_input de la API key del sidebar si querés que sea transparente para el usuario.

---

## Stack

| Componente | Descripción |
|---|---|
| `streamlit` | UI y chat interface |
| `anthropic` | Claude para parsear intenciones y generar respuestas |
| `curl_cffi` | Requests a SofaScore impersonando Chrome (evita bloqueos) |

## Deportes soportados

- ⚽ Fútbol (football)
- 🏀 Basketball (NBA, LNB Argentina)
- 🏎️ Motorsport (F1)
- 🎾 Tenis
- 🏒 Hockey

## Ejemplos de consultas

- *¿Cuándo juega Boca?*
- *Próximos partidos de la Champions League*
- *Liga Profesional esta semana*
- *¿Hay F1 este fin de semana?*
- *Partidos de River en Libertadores*
- *NBA hoy*
