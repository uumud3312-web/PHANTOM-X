
from flask import Flask, render_template_string
from flask_socketio import SocketIO, emit

app = Flask(__name__)
app.config["SECRET_KEY"] = "zaloo-chat-dev"

socketio = SocketIO(app, cors_allowed_origins="*")

HTML = """
<!DOCTYPE html>
<html lang="az">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>ZALOO</title>

<style>
* { box-sizing:border-box; }

body {
    margin:0;
    background:#101820;
    color:white;
    font-family:Arial,sans-serif;
}

header {
    height:72px;
    background:#172c35;
    display:flex;
    align-items:center;
    padding:0 18px;
    gap:13px;
    border-bottom:1px solid #29434d;
}

.logo {
    width:43px;
    height:43px;
    border-radius:50%;
    background:linear-gradient(135deg,#00d6a0,#087bba);
    display:flex;
    justify-content:center;
    align-items:center;
    font-size:23px;
    font-weight:bold;
}

.brand {
    font-size:25px;
    font-weight:bold;
    letter-spacing:2px;
}

.status {
    font-size:12px;
    color:#21d9a2;
    margin-top:4px;
}

#messages {
    height:calc(100dvh - 150px);
    overflow-y:auto;
    padding:18px 12px;
    background:
    radial-gradient(circle at center,#1b303a,#101820);
}

.welcome {
    text-align:center;
    color:#a9bdc5;
    margin:35px 10px;
    font-size:14px;
}

.msg {
    background:#203943;
    border:1px solid #2b5058;
    padding:11px 14px;
    margin:12px 0;
    border-radius:5px 16px 16px 16px;
    max-width:85%;
    overflow-wrap:anywhere;
}

.msg strong {
    display:block;
    color:#27d9b0;
    font-size:13px;
    margin-bottom:6px;
}

.msg p {
    margin:0;
    font-size:15px;
    line-height:1.5;
}

form {
    position:fixed;
    bottom:0;
    left:0;
    width:100%;
    min-height:78px;
    padding:12px;
    display:flex;
    gap:8px;
    background:#172c35;
    border-top:1px solid #29434d;
}

input {
    min-width:0;
    border:1px solid #36515a;
    background:#233b45;
    color:white;
    padding:13px;
    border-radius:13px;
    outline:none;
    font-size:14px;
}

#name {
    width:85px;
}

#msg {
    flex:1;
}

button {
    border:0;
    border-radius:13px;
    padding:0 18px;
    background:#00b991;
    color:white;
    font-weight:bold;
    font-size:15px;
}

button:active {
    background:#008e70;
}

input::placeholder {
    color:#a2b3b9;
}
</style>
</head>

<body>

<header>
    <div class="logo">Z</div>
    <div>
        <div class="brand">ZALOO</div>
        <div class="status">● Mesajlaşma aktivdir</div>
    </div>
</header>

<div id="messages">
    <div class="welcome">
        <h3>ZALOO-ya xoş gəlmisən!</h3>
        Burada söhbətə başlaya bilərsən.
    </div>
</div>

<form id="form">
    <input id="name" placeholder="Adın" required>
    <input id="msg" placeholder="Mesaj yaz..." required>
    <button type="submit">➤</button>
</form>

<script src="https://cdn.socket.io/4.8.1/socket.io.min.js"></script>

<script>
const socket = io();
const messages = document.getElementById("messages");

socket.on("message", data => {
    const div = document.createElement("div");
    div.className = "msg";

    const name = document.createElement("strong");
    name.textContent = data.name;

    const text = document.createElement("p");
    text.textContent = data.text;

    div.appendChild(name);
    div.appendChild(text);

    messages.appendChild(div);
    messages.scrollTop = messages.scrollHeight;
});

document.getElementById("form").onsubmit = function(e) {
    e.preventDefault();

    const name = document.getElementById("name").value.trim();
    const msg = document.getElementById("msg").value.trim();

    if (!name || !msg) return;

    socket.emit("message", {
        name: name,
        text: msg
    });

    document.getElementById("msg").value = "";
};
</script>

</body>
</html>
"""

@app.route("/")
def home():
    return render_template_string(HTML)

@socketio.on("message")
def handle_message(data):
    name = str(data.get("name", "Qonaq"))[:30]
    message = str(data.get("text", ""))[:1000]

    if message.strip():
        emit(
            "message",
            {"name": name, "text": message},
            broadcast=True
        )

if __name__ == "__main__":
    socketio.run(
        app,
        host="0.0.0.0",
        port=5000
    )
