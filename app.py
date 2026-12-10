from flask import Flask, render_template_string, request
from flask_socketio import SocketIO, emit

app = Flask(__name__)
app.config["SECRET_KEY"] = "phantom-x-chat-dev"
socketio = SocketIO(app, cors_allowed_origins=[])

HTML = """
<!DOCTYPE html>
<html lang="az">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PHANTOM X CHAT</title>
<style>
body {background:#090914;color:white;font-family:Arial;margin:0}
header {background:#17172b;padding:20px;text-align:center}
h2 {color:#a78bfa}
#messages {height:65vh;overflow:auto;padding:15px}
.msg {background:#24243c;padding:12px;margin:9px;border-radius:12px}
form {display:flex;position:fixed;bottom:15px;width:96%;left:2%}
input {flex:1;padding:14px;border-radius:12px;border:0}
button {background:#8055ff;color:white;border:0;padding:14px;border-radius:12px}
</style>
</head>
<body>
<header><h2>👻 PHANTOM X CHAT</h2>Mesajlaşma sistemi</header>
<div id="messages"></div>
<form id="form">
<input id="name" placeholder="Adın" required>
<input id="msg" placeholder="Mesajını yaz..." required>
<button>Göndər</button>
</form>
<script src="https://cdn.socket.io/4.8.1/socket.io.min.js"></script>
<script>
const socket = io();
const messages = document.getElementById('messages');
socket.on('message', data => {
const div=document.createElement('div');
div.className='msg';
div.textContent=data.name + ': ' + data.text;
messages.appendChild(div);
messages.scrollTop=messages.scrollHeight;
});
document.getElementById('form').onsubmit=e=>{
e.preventDefault();
socket.emit('message',{
name:document.getElementById('name').value,
text:document.getElementById('msg').value
});
document.getElementById('msg').value='';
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
        emit("message", {"name": name, "text": message}, broadcast=True)

if __name__ == "__main__":
    print("PHANTOM X CHAT started!")
    socketio.run(app, host="0.0.0.0", port=5000)
