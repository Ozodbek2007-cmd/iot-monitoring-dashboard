import json
import os
import threading
import time
from flask import Flask, jsonify, render_template_string
import paho.mqtt.client as mqtt

app = Flask(__name__)
lock = threading.Lock()

MQTT_HOST = os.getenv('MQTT_HOST', '192.168.232.253')
MQTT_PORT = int(os.getenv('MQTT_PORT', '1883'))

state = {
    'connected': False,
    'broker': f'{MQTT_HOST}:{MQTT_PORT}',
    'sensors': {
        'thermo': {'data': {}, 'updated': None},
        'distance': {'data': {}, 'updated': None},
        'knob': {'data': {}, 'updated': None},
        'movement': {'data': {}, 'updated': None},
        'buttons': {'data': {}, 'updated': None}
    }
}

SENSOR_META = [
    ('thermo', 'Thermo', 'arduino/thermo'),
    ('distance', 'Distance', 'arduino/distance'),
    ('knob', 'Knob', 'arduino/knob'),
    ('movement', 'Movement', 'arduino/movement'),
    ('buttons', 'Buttons', 'arduino/buttons'),
]


def process_message(topic, payload_bytes):
    sensor_name = topic.rsplit('/', 1)[-1]
    if not topic.startswith('arduino/') or sensor_name not in state['sensors']:
        return
    try:
        payload = json.loads(payload_bytes.decode('utf-8'))
        if not isinstance(payload, dict):
            return
        with lock:
            state['sensors'][sensor_name]['data'] = payload
            state['sensors'][sensor_name]['updated'] = time.time()
    except (json.JSONDecodeError, UnicodeDecodeError):
        pass


def on_connect(client, userdata, flags, reason_code, properties):
    with lock:
        state['connected'] = (reason_code == 0)
    client.subscribe('arduino/thermo')
    client.subscribe('arduino/distance')
    client.subscribe('arduino/knob')
    client.subscribe('arduino/movement')
    client.subscribe('arduino/buttons')


def on_disconnect(client, userdata, disconnect_flags, reason_code, properties):
    with lock:
        state['connected'] = False


def on_message(client, userdata, msg):
    process_message(msg.topic, msg.payload)


def start_mqtt():
    mqttc = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    mqttc.on_connect = on_connect
    mqttc.on_disconnect = on_disconnect
    mqttc.on_message = on_message
    mqttc.reconnect_delay_set(1, 30)
    mqttc.connect_async(MQTT_HOST, MQTT_PORT, 60)
    mqttc.loop_start()


@app.route('/')
def index():
    return render_template_string('''
        <!DOCTYPE html>
        <html lang="en">
        <head>
            <meta charset="UTF-8">
            <meta name="viewport" content="width=device-width, initial-scale=1.0">
            <title>Home — IoT Dashboard</title>
            <style>
                :root {
                    --bg: #0f172a;
                    --panel: #1e293b;
                    --panel-2: #0b1220;
                    --text: #f8fafc;
                    --muted: #94a3b8;
                    --border: #334155;
                    --ok: #22c55e;
                    --bad: #ef4444;
                    --accent: #38bdf8;
                }
                * { box-sizing: border-box; }
                body {
                    margin: 0;
                    padding: 24px;
                    font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
                    background: var(--bg);
                    color: var(--text);
                }
                .container {
                    max-width: 1120px;
                    margin: 0 auto;
                }
                .topbar {
                    display: flex;
                    flex-wrap: wrap;
                    align-items: center;
                    justify-content: space-between;
                    gap: 16px;
                    background: var(--panel);
                    border: 1px solid var(--border);
                    border-radius: 14px;
                    padding: 18px 22px;
                    margin-bottom: 22px;
                }
                h1 {
                    margin: 0;
                    font-size: 1.5rem;
                }
                .broker-label {
                    color: var(--muted);
                    font-size: 0.9rem;
                    margin-top: 4px;
                }
                .status-box {
                    display: inline-flex;
                    align-items: center;
                    gap: 10px;
                    padding: 8px 14px;
                    border-radius: 999px;
                    background: var(--panel-2);
                    border: 1px solid var(--border);
                    font-weight: 600;
                }
                .dot {
                    width: 10px;
                    height: 10px;
                    border-radius: 50%;
                    background: var(--bad);
                }
                .dot.online {
                    background: var(--ok);
                    box-shadow: 0 0 10px var(--ok);
                }
                .grid {
                    display: grid;
                    grid-template-columns: repeat(auto-fit, minmax(300px, 1fr));
                    gap: 16px;
                }
                .card {
                    background: var(--panel);
                    border: 1px solid var(--border);
                    border-radius: 14px;
                    padding: 18px;
                    display: flex;
                    flex-direction: column;
                    gap: 10px;
                }
                .card-head {
                    display: flex;
                    align-items: baseline;
                    justify-content: space-between;
                    gap: 8px;
                }
                .card h2 {
                    margin: 0;
                    font-size: 1.15rem;
                    color: var(--accent);
                }
                .topic {
                    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
                    font-size: 0.78rem;
                    color: var(--muted);
                }
                .updated {
                    font-size: 0.8rem;
                    color: var(--muted);
                }
                pre {
                    margin: 0;
                    padding: 12px;
                    border-radius: 10px;
                    background: var(--panel-2);
                    border: 1px solid var(--border);
                    color: #e2e8f0;
                    font-size: 0.85rem;
                    overflow-x: auto;
                    min-height: 76px;
                }
            </style>
            <script>
                function formatUpdated(ts) {
                    if (!ts) return 'No data yet';
                    return 'Updated: ' + new Date(ts * 1000).toLocaleTimeString();
                }

                function updateDashboard() {
                    fetch('/api/sensors')
                        .then(response => response.json())
                        .then(data => {
                            const isConnected = Boolean(data.connected);
                            const statusEl = document.getElementById('mqtt-status');
                            const dotEl = document.getElementById('status-dot');
                            if (statusEl) statusEl.textContent = String(isConnected);
                            if (dotEl) {
                                dotEl.className = isConnected ? 'dot online' : 'dot';
                            }

                            const keys = ['thermo', 'distance', 'knob', 'movement', 'buttons'];
                            keys.forEach(key => {
                                const sensor = (data.sensors && data.sensors[key]) || { data: {}, updated: null };
                                const preEl = document.getElementById(key);
                                const updEl = document.getElementById(key + '-updated');
                                if (preEl) {
                                    preEl.textContent = JSON.stringify(sensor.data || {}, null, 2);
                                }
                                if (updEl) {
                                    updEl.textContent = formatUpdated(sensor.updated);
                                }
                            });
                        })
                        .catch(() => {});
                }

                setInterval(updateDashboard, 1000);
                window.addEventListener('DOMContentLoaded', updateDashboard);
            </script>
        </head>
        <body>
            <div class="container">
                <div class="topbar">
                    <div>
                        <h1>Home</h1>
                        <div class="broker-label">Broker: {{ state.broker }}</div>
                    </div>
                    <div class="status-box">
                        <span id="status-dot" class="dot {% if state.connected %}online{% endif %}"></span>
                        <span>MQTT Status — Connected: <span id="mqtt-status">{{ state.connected }}</span></span>
                    </div>
                </div>

                <div class="grid">
                    {% for key, title, topic in sensors_meta %}
                    <div class="card">
                        <div class="card-head">
                            <h2>{{ title }}</h2>
                            <span class="topic">{{ topic }}</span>
                        </div>
                        <div id="{{ key }}-updated" class="updated">No data yet</div>
                        <pre id="{{ key }}">{{ state.sensors[key].data | tojson(indent=2) }}</pre>
                    </div>
                    {% endfor %}
                </div>
            </div>
        </body>
        </html>
    ''', state=state, sensors_meta=SENSOR_META)


@app.route('/api/sensors')
def api_sensors():
    with lock:
        return jsonify(state)


if __name__ == '__main__':
    start_mqtt()
    app.run(host='0.0.0.0', port=5000)