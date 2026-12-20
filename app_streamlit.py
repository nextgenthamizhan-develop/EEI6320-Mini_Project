

import time

import streamlit as st
import matplotlib.pyplot as plt
from waste_agents import load_bins, run_round, waste_kg

st.set_page_config(page_title="Waste Agent System", layout="wide")


st.markdown(
    """
    <style>
    #MainMenu {visibility: hidden;}
    header {visibility: hidden;}
    footer {visibility: hidden;}
    [data-testid="stToolbar"] {display: none;}
    [data-testid="stDecoration"] {display: none;}
    [data-testid="stStatusWidget"] {display: none;}
    [data-testid="stAppDeployButton"] {display: none;}
    [data-testid="stHeader"] {display: none;}
    .block-container {padding-top: 0.3rem; padding-bottom: 0.2rem;}
    h1 {font-size: 1.25rem !important; padding: 0.1rem 0 !important; margin-bottom: 0.3rem !important; line-height: 1.25 !important;}
    [data-testid="stTable"] table {font-size: 0.82rem !important;}
    [data-testid="stTable"] td, [data-testid="stTable"] th {padding: 3px 8px !important;}
    p, li {font-size: 0.85rem !important; margin-bottom: 0.15rem !important;}
    [data-testid="stMetricValue"] {font-size: 1.15rem !important;}
    [data-testid="stMetricLabel"] {font-size: 0.75rem !important;}
    [data-testid="stMetricDelta"] {font-size: 0.7rem !important;}
    [data-testid="stDataFrame"] {font-size: 12px !important;}
    .stButton button {font-size: 0.8rem !important; padding: 0.12rem 0.5rem !important; min-height: 1.9rem !important;}
    [data-testid="stVerticalBlock"] {gap: 0.4rem !important;}
    [data-testid="stElementContainer"] {margin-bottom: 0.1rem !important;}
    [data-testid="stSelectbox"] label {font-size: 0.8rem !important;}
    button[kind="primary"] {background-color: #a5d6a7 !important; color: #1b5e20 !important; border-color: #81c784 !important;}
    [data-testid="stNumberInput"] > div {border-color: #cccccc !important;}
    [data-testid="stNumberInput"] input:focus {border-color: #888888 !important; box-shadow: none !important;}
    [data-testid="stNumberInput"] button {color: #333333 !important; background-color: #f0f0f0 !important;}
    [data-testid="stNumberInput"] button:hover, [data-testid="stNumberInput"] button:focus, [data-testid="stNumberInput"] button:active {color: #111111 !important; background-color: #e0e0e0 !important; box-shadow: none !important;}
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("Intelligent Waste Management and Collection System")


if "bins" not in st.session_state:
    st.session_state.bins = load_bins()
if "state" not in st.session_state:
    st.session_state.state = None


col_step1, col_bin, col_slider, col_set, col_reset = st.columns([0.9, 2.0, 1.5, 0.8, 1], gap="small")

with col_step1:
    if st.button("Step 1: Run Agents", type="primary", use_container_width=True):
        st.session_state.bins = load_bins()
        st.session_state.state = run_round(st.session_state.bins)

with col_bin:
    bin_labels = [f"{b['id']} - {b['place']}" for b in st.session_state.bins]
    chosen_label = st.selectbox("Step 2: Select a bin (live test)", bin_labels, index=3,
                                label_visibility="collapsed")
    chosen = chosen_label.split(" - ")[0]

with col_slider:
   
    current_level = int(next(b["level"] for b in st.session_state.bins if b["id"] == chosen))
    slider_level = st.number_input("Level %", min_value=0, max_value=100,
                                   value=current_level, step=1, key=f"level_{chosen}")

with col_set:
    if st.button("Set level", use_container_width=True):
        for b in st.session_state.bins:
            if b["id"] == chosen:
                b["level"] = float(slider_level)
        st.session_state.state = run_round(st.session_state.bins)

with col_reset:
    if st.button("Reset all bins", use_container_width=True):
        st.session_state.bins = load_bins()
        st.session_state.state = None

state = st.session_state.state
if state is None:
    st.info("Click **Step 1: Run Agents** to start.")
else:
  
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Intelligent route", f"{state['route_km']} km", f"Fixed {state['fixed_km']} km")
    c2.metric("Fuel per ton", f"{state['fuel_per_ton']} L/t", f"Fixed {state['fixed_fuel_per_ton']} L/t")
    c3.metric("Collected", f"{state['collected_kg']} kg")
    c4.metric("Diverted from landfill", f"{state['diverted_kg']} kg")

    route_text = " -> ".join(["DEPOT"] + [b["id"] for b in state["route"]] + ["DEPOT"])
    saved_km = round(state["fixed_km"] - state["route_km"], 2)
    saved_pct = round((state["fixed_km"] - state["route_km"]) / state["fixed_km"] * 100, 1)
    st.write(f"**Route:** {route_text}   |   **Saved:** {saved_km} km ({saved_pct}%)")

   
    left, right = st.columns([11, 9])

    def draw_on(ax, truck_xy=None):
        for b in state["bins"]:
            color = "red" if b["status"] == "CRITICAL" else "orange" if b["status"] == "WARNING" else "green"
            ax.scatter(b["x"], b["y"], s=220, color=color)
            label_offset = (-38, 6) if b["x"] >= 5 else (6, 6)
            ax.annotate(f"{b['id']}\n{b['level']:.0f}%", (b["x"], b["y"]), textcoords="offset points",
                        xytext=label_offset, fontsize=10)
        ax.set_xlim(-0.9, 6.2)
        ax.set_ylim(-0.9, 6.2)
        ax.scatter(0, 0, s=280, marker="s", color="black")
        ax.annotate("DEPOT", (0, 0), textcoords="offset points", xytext=(-8, -22), fontsize=11)
        pts = [(0, 0)] + [(b["x"], b["y"]) for b in state["route"]] + [(0, 0)]
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color="blue", linewidth=2.5)
        if truck_xy is not None:
            ax.scatter(truck_xy[0], truck_xy[1], s=460, marker="s", color="black", zorder=5)
            ax.annotate("TRUCK", truck_xy, textcoords="offset points", xytext=(9, 9),
                        fontsize=11, fontweight="bold")
        ax.set_xlabel("x (km)", fontsize=12)
        ax.set_ylabel("y (km)", fontsize=12)
        ax.set_title("Truck route", fontsize=14)
        ax.grid(True, alpha=0.3)

    def make_truck_gif():
        import tempfile

        from matplotlib.animation import FuncAnimation, PillowWriter

        pts = [(0, 0)] + [(b["x"], b["y"]) for b in state["route"]] + [(0, 0)]
        frames = []
        for i in range(len(pts) - 1):
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            for s in range(7):
                frames.append((x1 + (x2 - x1) * s / 6, y1 + (y2 - y1) * s / 6))
            frames.append(pts[i + 1])
        fig, ax = plt.subplots(figsize=(7.2, 3.5), dpi=110)
        fig.tight_layout()

        def update(frame_no):
            ax.clear()
            draw_on(ax, frames[frame_no])
            fig.tight_layout()

        anim = FuncAnimation(fig, update, frames=len(frames), interval=130)
        with tempfile.NamedTemporaryFile(suffix=".gif", delete=False) as tmp:
            tmp_path = tmp.name
        anim.save(tmp_path, writer=PillowWriter(fps=8))
        plt.close(fig)
        with open(tmp_path, "rb") as f:
            return f.read()

    def show_truck_chart():
   
        import os

        route_gifs = {
            ("B03", "B07", "B02", "B01", "B05"): "truck_step1.gif",
            ("B07", "B02", "B04", "B05", "B01", "B03"): "truck_b04_95.gif",
            ("B03", "B07", "B02", "B06", "B01", "B05"): "truck_b06_95.gif",
        }
        gif_name = route_gifs.get(tuple(b["id"] for b in state["route"]))
        gif_path = os.path.join(os.path.dirname(__file__), "gifs", gif_name) if gif_name else None
        if gif_path and os.path.exists(gif_path):
            import base64
            import io

            import streamlit.components.v1 as components
            from PIL import Image

            with open(gif_path, "rb") as f:
                gif_bytes = f.read()
            final_path = gif_path.replace(".gif", "_final.png")
            with open(final_path, "rb") as f:
                final_bytes = f.read()
            im = Image.open(io.BytesIO(gif_bytes))
            total_ms = 0
            try:
                while True:
                    total_ms += im.info.get("duration", 125)
                    im.seek(im.tell() + 1)
            except EOFError:
                pass
            gif_b64 = base64.b64encode(gif_bytes).decode()
            final_b64 = base64.b64encode(final_bytes).decode()
            components.html(
                f"""
                <div style="font-family:sans-serif;">
                  <img id="truckimg" src="data:image/gif;base64,{gif_b64}" style="width:62%;display:block;margin:0 auto;">
                  <div style="text-align:center;color:#666;font-size:13px;margin-top:2px;">
                    Truck moving on the route (DEPOT to bins and back to DEPOT)</div>
                  <div id="done" style="display:none;background:#d3e9d2;color:#1d5c2e;
                       border-radius:8px;padding:10px 14px;margin-top:8px;font-size:15px;">
                    Truck finished the route and came back to DEPOT.</div>
                </div>
                <script>
                  setTimeout(function() {{
                    document.getElementById('truckimg').src =
                      'data:image/png;base64,{final_b64}';
                    document.getElementById('done').style.display = 'block';
                  }}, {total_ms});
                </script>
                """,
                height=350,
            )
        else:
            gif_key = tuple(b["id"] for b in state["route"]) + tuple(
                round(b["level"]) for b in state["bins"])
            if st.session_state.get("truck_gif_key") != gif_key:
                with st.spinner("Loading the truck route..."):
                    st.session_state["truck_gif"] = make_truck_gif()
                    st.session_state["truck_gif_key"] = gif_key
            st.image(st.session_state["truck_gif"],
                     caption="Truck moving on the route (DEPOT to bins and back to DEPOT)")
            st.success("Truck finished the route and came back to DEPOT.")

   
    with right:
        st.write("**Agent messages**")
        st.markdown("<div style='height:10px'></div>", unsafe_allow_html=True)
        with st.container(height=250):
            for m in state["messages"]:
                st.write(m)

    with left:
        try:
            show_truck_chart()
        except Exception:
            # Safe fallback: plain chart, so the demo never breaks.
            fig, ax = plt.subplots(figsize=(7.2, 3.5), dpi=110)
            draw_on(ax, (0, 0))
            fig.tight_layout()
            st.pyplot(fig)
            plt.close(fig)
            st.success("Truck finished the route and came back to DEPOT.")


    st.write("**Bin decisions**")
    st.markdown("<div style='height:6px'></div>", unsafe_allow_html=True)
    rows = []
    for b in state["bins"]:
        rows.append({
            "Bin": b["id"],
            "Place": b["place"],
            "Level %": round(b["level"]),
            "Fill %/h": f"{b['fill']:.1f}",
            "Overflow (h)": f"{b['overflow_in_h']:.1f}",
            "Status": b["status"],
            "Score": f"{b['score']:.1f}",
            "Decision": b["decision"],
            "Waste (kg)": f"{waste_kg(b):.1f}",
        })

    st.table(rows)
