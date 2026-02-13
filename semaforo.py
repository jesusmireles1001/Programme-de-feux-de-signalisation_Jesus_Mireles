import os
import json
import time
import threading
import requests
from flask import Flask, jsonify, request, render_template_string

app = Flask(__name__)

# --- CONFIGURACIÓN PERSISTENTE ---
CONFIG_FILE = "semaforos_independientes.json"

def load_config():
    if os.path.exists(CONFIG_FILE):
        with open(CONFIG_FILE, "r") as f:
            return json.load(f)
    return {"lights": {}}

def save_config():
    with open(CONFIG_FILE, "w") as f:
        json.dump(config, f)

config = load_config()

# --- LÓGICA DE CONTROL INDEPENDIENTE ---

def send_to_hardware(ip, color):
    """Envía la orden física a una IP específica."""
    try:
        url = f"http://{ip}:5000/immediate/{color}"
        requests.get(url, timeout=0.5)
    except:
        pass # Silenciar errores de conexión en el motor

def traffic_engine():
    """Motor principal que gestiona los tiempos de cada semáforo por separado."""
    while True:
        for ip, data in list(config["lights"].items()):
            if data["mode"] == "sequence":
                # Si el tiempo se agotó, pasar al siguiente color
                if time.time() >= data.get("next_change", 0):
                    # Definir el orden: Green -> Yellow -> Red
                    order = ["green", "yellow", "red"]
                    current_idx = order.index(data["active_color"]) if data["active_color"] in order else 2
                    next_idx = (current_idx + 1) % len(order)
                    next_color = order[next_idx]
                    
                    # Actualizar estado
                    data["active_color"] = next_color
                    # Obtener tiempo del nuevo color (convertir a float)
                    duration = float(data["times"].get(next_color, 5))
                    data["next_change"] = time.time() + duration
                    
                    # Enviar al hardware
                    threading.Thread(target=send_to_hardware, args=(ip, next_color), daemon=True).start()
        
        time.sleep(0.1) # Precisión de 100ms

# Iniciar motor
threading.Thread(target=traffic_engine, daemon=True).start()

# --- RUTAS DE LA API ---

@app.route('/')
def index():
    return render_template_string(HTML_TEMPLATE)

@app.route('/status')
def get_status():
    return jsonify(config)

@app.route('/add_light', methods=['POST'])
def add_light():
    ip = request.json.get("ip", "").strip()
    if ip and ip not in config["lights"]:
        config["lights"][ip] = {
            "active_color": "off",
            "mode": "manual",
            "times": {"red": 5, "yellow": 2, "green": 5},
            "next_change": 0
        }
        save_config()
    return jsonify(config)

@app.route('/remove_light', methods=['POST'])
def remove_light():
    ip = request.json.get("ip")
    if ip in config["lights"]:
        del config["lights"][ip]
        save_config()
    return jsonify(config)

@app.route('/manual_control', methods=['POST'])
def manual_control():
    data = request.json
    ip, color = data.get("ip"), data.get("color")
    if ip in config["lights"]:
        config["lights"][ip]["mode"] = "manual"
        config["lights"][ip]["active_color"] = color
        send_to_hardware(ip, color)
        save_config()
    return jsonify(config)

@app.route('/start_indiv_sequence', methods=['POST'])
def start_indiv_sequence():
    data = request.json
    ip = data.get("ip")
    if ip in config["lights"]:
        config["lights"][ip]["times"] = {
            "red": float(data.get("red", 5)),
            "yellow": float(data.get("yellow", 2)),
            "green": float(data.get("green", 5))
        }
        config["lights"][ip]["mode"] = "sequence"
        config["lights"][ip]["active_color"] = "green" # Empezar siempre en verde
        config["lights"][ip]["next_change"] = time.time() + config["lights"][ip]["times"]["green"]
        send_to_hardware(ip, "green")
        save_config()
    return jsonify(config)

@app.route('/global_action', methods=['POST'])
def global_action():
    action = request.json.get("action")
    for ip, data in config["lights"].items():
        if action == "off":
            data["mode"] = "manual"
            data["active_color"] = "off"
            send_to_hardware(ip, "off")
        elif action == "sync_sequence":
            # Iniciar todos en verde con los tiempos actuales de cada uno
            data["mode"] = "sequence"
            data["active_color"] = "green"
            data["next_change"] = time.time() + data["times"]["green"]
            send_to_hardware(ip, "green")
    save_config()
    return jsonify(config)


# --- INTERFAZ DINÁMICA ---
HTML_TEMPLATE = """
<!DOCTYPE html>
<html lang="es">
<head>
    <meta charset="UTF-8">
    <title>Semaforo Master - Multi-Task</title>
    <style>
        :root { --bg: #0a0a0a; --card: #161616; --blue: #2196F3; --red: #f44336; --yellow: #ffeb3b; --green: #4caf50; }
        body { font-family: 'Segoe UI', sans-serif; background: var(--bg); color: #fff; margin: 0; padding: 20px; }
        .container { max-width: 1300px; margin: auto; }
        .top-bar { display: flex; justify-content: space-between; align-items: center; background: #111; padding: 15px 25px; border-radius: 10px; margin-bottom: 25px; border: 1px solid #222; }
        .main-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(350px, 1fr)); gap: 20px; }
        .light-card { background: var(--card); border-radius: 15px; padding: 20px; border: 1px solid #333; position: relative; transition: 0.3s; }
        .light-card:hover { border-color: #444; box-shadow: 0 5px 15px rgba(0,0,0,0.4); }
        .ip-header { font-family: monospace; color: var(--blue); margin-bottom: 15px; font-size: 1.1em; display: flex; justify-content: space-between; }
        .card-content { display: flex; gap: 20px; }
        .lamp { background: #000; width: 45px; padding: 10px; border-radius: 20px; display: flex; flex-direction: column; gap: 10px; border: 2px solid #222; }
        .circle { width: 45px; height: 45px; border-radius: 50%; opacity: 0.05; transition: 0.3s; }
        .red.active { background: var(--red); opacity: 1; box-shadow: 0 0 20px var(--red); }
        .yellow.active { background: var(--yellow); opacity: 1; box-shadow: 0 0 20px var(--yellow); }
        .green.active { background: var(--green); opacity: 1; box-shadow: 0 0 20px var(--green); }
        .controls { flex: 1; }
        .time-inputs { display: grid; grid-template-columns: repeat(3, 1fr); gap: 5px; margin-bottom: 10px; }
        .time-inputs div { font-size: 10px; text-align: center; color: #888; }
        input[type="number"], input[type="text"] { background: #222; border: 1px solid #444; color: #fff; padding: 5px; border-radius: 4px; width: 100%; box-sizing: border-box; }
        .btn { border: none; padding: 8px; border-radius: 4px; cursor: pointer; font-weight: bold; font-size: 0.8em; text-transform: uppercase; transition: 0.2s; }
        .btn:active { transform: scale(0.95); }
        .btn-manual { display: grid; grid-template-columns: repeat(4, 1fr); gap: 5px; margin-bottom: 15px; }
        .mode-badge { font-size: 0.7em; padding: 2px 6px; border-radius: 10px; background: #333; }
        .delete-x { color: #555; cursor: pointer; border: none; background: none; font-size: 1.2em; }
        .delete-x:hover { color: var(--red); }
    </style>
</head>
<body>

<div class="container">
    <div class="top-bar">
        <h2 style="margin:0">🚦 Master Multi-Task</h2>
        <div style="display: flex; gap: 10px; align-items: center;">
            <input type="text" id="newIp" placeholder="Nueva IP (ej: 192.168.1.10)" style="width: 200px; margin:0">
            <button class="btn" style="background: var(--blue); color:white" onclick="addLight()">Añadir</button>
            <div style="width: 2px; background: #333; height: 30px; margin: 0 10px;"></div>
            <button class="btn" style="background: #444; color:white" onclick="globalAction('sync_sequence')">Sincronizar Todos</button>
            <button class="btn" style="background: #a00; color:white" onclick="globalAction('off')">Apagar Todo</button>
        </div>
    </div>

    <div class="main-grid" id="mainGrid"></div>
</div>

<script>
    // Función para actualizar SOLO lo necesario sin borrar lo que el usuario escribe
    async function updateUI() {
        try {
            const res = await fetch('/status');
            const data = await res.json();
            const grid = document.getElementById('mainGrid');

            // 1. Eliminar tarjetas de IPs que ya no existen
            const currentCards = Array.from(grid.querySelectorAll('.light-card'));
            currentCards.forEach(card => {
                if (!data.lights[card.dataset.ip]) card.remove();
            });

            // 2. Crear o actualizar cada semáforo
            Object.entries(data.lights).forEach(([ip, light]) => {
                let card = document.querySelector(`.light-card[data-ip="${ip}"]`);
                
                if (!card) {
                    // Si la tarjeta no existe, la creamos desde cero
                    card = document.createElement('div');
                    card.className = 'light-card';
                    card.dataset.ip = ip;
                    card.innerHTML = `
                        <div class="ip-header">
                            <span>${ip} <span class="mode-badge" id="mode-${ip}">${light.mode.toUpperCase()}</span></span>
                            <button class="delete-x" onclick="removeLight('${ip}')">×</button>
                        </div>
                        <div class="card-content">
                            <div class="lamp">
                                <div id="red-${ip}" class="circle red"></div>
                                <div id="yellow-${ip}" class="circle yellow"></div>
                                <div id="green-${ip}" class="circle green"></div>
                            </div>
                            <div class="controls">
                                <div style="font-size: 0.8em; margin-bottom: 5px; color: #aaa;">Manual:</div>
                                <div class="btn-manual">
                                    <button class="btn" style="background:var(--red); color:white" onclick="manualControl('${ip}', 'red')">R</button>
                                    <button class="btn" style="background:var(--yellow); color:black" onclick="manualControl('${ip}', 'yellow')">A</button>
                                    <button class="btn" style="background:var(--green); color:white" onclick="manualControl('${ip}', 'green')">V</button>
                                    <button class="btn" style="background:#333; color:white" onclick="manualControl('${ip}', 'off')">✕</button>
                                </div>
                                <div style="font-size: 0.8em; margin-bottom: 5px; color: #aaa;">Tiempos Secuencia:</div>
                                <div class="time-inputs">
                                    <div>R<input type="number" id="tr-${ip}" value="${light.times.red}"></div>
                                    <div>A<input type="number" id="ty-${ip}" value="${light.times.yellow}"></div>
                                    <div>V<input type="number" id="tg-${ip}" value="${light.times.green}"></div>
                                </div>
                                <button class="btn" style="background: var(--blue); color:white; width: 100%;" onclick="startIndivSeq('${ip}')">Iniciar Ciclo Indiv.</button>
                            </div>
                        </div>
                    `;
                    grid.appendChild(card);
                }

                // 3. Actualizar SOLO lo visual (Luces y Modo)
                document.getElementById(`mode-${ip}`).innerText = light.mode.toUpperCase();
                
                const colors = ['red', 'yellow', 'green'];
                colors.forEach(c => {
                    const circle = document.getElementById(`${c}-${ip}`);
                    if (light.active_color === c) circle.classList.add('active');
                    else circle.classList.remove('active');
                });

                // 4. Actualizar Inputs de tiempo SOLO si el usuario no tiene el foco en ellos
                const inputs = { 'tr': light.times.red, 'ty': light.times.yellow, 'tg': light.times.green };
                Object.entries(inputs).forEach(([prefix, value]) => {
                    const inputEl = document.getElementById(`${prefix}-${ip}`);
                    // Si el usuario no está escribiendo en este input, actualizar con el valor del servidor
                    if (document.activeElement !== inputEl) {
                        inputEl.value = value;
                    }
                });
            });

        } catch(e) { console.error("Error en update:", e); }
    }

    async function addLight() {
        const ip = document.getElementById('newIp').value;
        if(!ip) return;
        await fetch('/add_light', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({ip}) });
        document.getElementById('newIp').value = "";
        updateUI();
    }

    async function removeLight(ip) {
        if(!confirm("¿Eliminar " + ip + "?")) return;
        await fetch('/remove_light', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({ip}) });
        updateUI();
    }

    async function manualControl(ip, color) {
        await fetch('/manual_control', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({ip, color}) });
        updateUI();
    }

    async function startIndivSeq(ip) {
        const payload = {
            ip: ip,
            red: document.getElementById('tr-'+ip).value,
            yellow: document.getElementById('ty-'+ip).value,
            green: document.getElementById('tg-'+ip).value
        };
        await fetch('/start_indiv_sequence', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload) });
        updateUI();
    }

    async function globalAction(action) {
        await fetch('/global_action', { method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({action}) });
        updateUI();
    }

    setInterval(updateUI, 1000);
    updateUI();
</script>
</body>
</html>
"""
if __name__ == '__main__':
    # Ejecutamos en el puerto 5001 para evitar conflictos
    app.run(host='0.0.0.0', port=5001, debug=False)