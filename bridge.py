"""Pont PC : reçoit le téléphone (WebSocket) et crée une manette Xbox virtuelle.
Sert aussi la page : ouvre l'adresse affichée sur le téléphone, la connexion est automatique.
Prérequis (Windows) : pilote ViGEmBus + `pip install aiohttp vgamepad`."""
import asyncio, json, socket
from pathlib import Path
from aiohttp import web, WSMsgType
import vgamepad as vg

PORT = 8765
B = vg.XUSB_BUTTON
# Touches de la manette -> fonctions. None = désactivé. À ajuster selon tes réglages dans le jeu / BlueStacks.
MAP = {
    "gear_up": B.XUSB_GAMEPAD_RIGHT_SHOULDER, "gear_down": B.XUSB_GAMEPAD_LEFT_SHOULDER,
    "horn": B.XUSB_GAMEPAD_A, "headlights": B.XUSB_GAMEPAD_Y, "wipers": B.XUSB_GAMEPAD_X,
    "left": B.XUSB_GAMEPAD_DPAD_LEFT, "right": B.XUSB_GAMEPAD_DPAD_RIGHT, "hazard": B.XUSB_GAMEPAD_DPAD_UP,
    "engineBrake": B.XUSB_GAMEPAD_B, "parking": B.XUSB_GAMEPAD_RIGHT_THUMB, "engine": B.XUSB_GAMEPAD_START,
}
pad = vg.VX360Gamepad()
prev = {}
pulses = asyncio.Queue()  # impulsions envoyées à part, pour ne pas retarder volant et pédales

def gnum(g):
    return -1 if g == "R" else 0 if g == "N" else 1 if g == "D" else int(g)

async def pulse(btn, ms=80):
    if btn is None: return
    pad.press_button(button=btn); pad.update(); await asyncio.sleep(ms / 1000)
    pad.release_button(button=btn); pad.update(); await asyncio.sleep(0.04)

async def pulse_worker():
    while True: await pulse(await pulses.get())

async def apply(d):
    pad.left_joystick_float(x_value_float=max(-1, min(1, d["steering"])), y_value_float=0)
    pad.right_trigger_float(value_float=d["throttle"]); pad.left_trigger_float(value_float=d["brake"])
    if d.get("horn"): pad.press_button(button=MAP["horn"])
    else: pad.release_button(button=MAP["horn"])
    pad.update()
    # Boutons à bascule : une impulsion à chaque changement d'état
    for k in ("headlights", "wipers", "left", "right", "hazard", "engineBrake", "parking", "engine"):
        if k in prev and prev[k] != d.get(k): pulses.put_nowait(MAP[k])
    # Boîte : une impulsion haut/bas par cran (R-N-D en auto, R-N-1..12 en manuelle)
    if "gear" in prev and prev.get("mode") == d.get("mode") and prev["gear"] != d["gear"]:
        delta = gnum(d["gear"]) - gnum(prev["gear"])
        for _ in range(abs(delta)): pulses.put_nowait(MAP["gear_up"] if delta > 0 else MAP["gear_down"])
    prev.update({k: d.get(k) for k in ("headlights", "wipers", "left", "right", "hazard", "engineBrake", "parking", "engine", "gear", "mode")})

async def ws_handler(req):
    ws = web.WebSocketResponse(); await ws.prepare(req); print("Téléphone connecté")
    async for m in ws:
        if m.type == WSMsgType.TEXT:
            try: await apply(json.loads(m.data))
            except Exception as e: print("Erreur:", e)
    prev.clear(); pad.reset(); pad.update(); print("Téléphone déconnecté"); return ws

async def start_worker(app):
    app["pulses"] = asyncio.create_task(pulse_worker())

app = web.Application()
app.on_startup.append(start_worker)
app.router.add_get("/ws", ws_handler)
app.router.add_get("/", lambda r: web.FileResponse(Path(__file__).parent / "index.html"))
app.router.add_static("/", Path(__file__).parent)

if __name__ == "__main__":
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("8.8.8.8", 80)); ip = s.getsockname()[0]; s.close()
    print(f"\nOuvre sur ton téléphone : http://{ip}:{PORT}\n(téléphone et PC sur le même Wi-Fi)\n")
    web.run_app(app, port=PORT, print=None)
