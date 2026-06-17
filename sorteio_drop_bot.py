import asyncio
import json
import re
import time
import random

# =========================
# CONFIGURAÇÕES E CARGA
# =========================
def load_json(filename, default):
    try:
        with open(filename, encoding="utf-8") as f:
            return json.load(f)
    except Exception as e:
        print(f"[ERRO] Falha ao ler {filename}: {e}")
        return default

CONFIG = load_json("config.json", {})
CUSTOM_COMMANDS = load_json("commands.json", {})

try:
    with open("streamers.txt", encoding="utf-8") as f:
        STREAMERS = [s.strip().lower() for s in f.readlines() if s.strip()]
except: 
    STREAMERS = []

NICK = CONFIG.get("username", "bot").lower()
TOKEN = CONFIG.get("oauth_token", "")
NICK_TO_SEND = CONFIG.get("nick_to_send", "Nick").replace('!', '').replace('#', '').strip()

# REGEX UNIVERSAL: Captura o canal e a mensagem, ignorando as tags @ do sistema
PATTERN_UNIVERSAL = re.compile(r"#(\w+)\s+:(.*)", re.IGNORECASE)

channels_state = {}
TEMPO_MAX_REPETICAO = 1000  
COOLDOWN_POS_VITORIA = 30  

FRASES_ATIVIDADE = [
    "opaaa", "gogo", "bora la", "sai zebra", "kkkk","aaaaa", "bbbb", "ai bb", "cccc", "uppppp", 
    "sorte", "agora vai", "vamoooo", "up", "go", "salve", "nice"
]

def log(channel, msg):
    print(f"[{time.strftime('%H:%M:%S')}] #{channel}: {msg}")

# =========================
# LÓGICA DE EXTRAÇÃO (RESTAURADA)
# =========================
def extract_my_code(msg: str):
    msg_low = msg.lower()
    # Limpeza de caracteres colados nos números
    clean_msg = msg_low.replace("?", "").replace("!", "").replace(":", "").replace(",", "")
    
    BLACKLIST_CODES = [NICK_TO_SEND.lower(), "seunick", "nick", "sorteio", "start", "confirmar"]

    # 1. Captcha padrão !ABC123
    pattern_cmd = rf"@{re.escape(NICK)}.*!([^\s|]+)"
    match_cmd = re.search(pattern_cmd, msg, re.IGNORECASE)
    if match_cmd:
        code = match_cmd.group(1).strip().rstrip('.!?,:;)]}')
        if code.lower() not in BLACKLIST_CODES and any(c.isalnum() for c in code):
            return code

    return None

async def send(writer, channel, message):
    try:
        writer.write(f"PRIVMSG #{channel} :{message}\r\n".encode("utf-8"))
        await writer.drain()
    except: pass

async def delayed_send(writer, channel, cmd, delay):
    await asyncio.sleep(delay)
    await send(writer, channel, cmd)
    log(channel, f"📤 Enviado: {cmd}")

# =========================
# PROCESSAMENTO PRINCIPAL
# =========================
async def processar_linha_comando(channel, message, writer=None):
    msg_low, agora = message.lower(), time.time()
    
    if channel not in channels_state:
        channels_state[channel] = {
            "last_entry_attempt": 0, 
            "last_win_time": 0,
            "entered": False, 
            "last_code": ""
        }
    state = channels_state[channel]

    # --- 1. IDENTIFICAÇÃO DE SORTEIO/VITÓRIA (Ajustado para Comunicados) ---
    match_giveaway = re.search(r"congratulations, (\w+)! you won the giveaway!", msg_low)
    
    if match_giveaway:
        ganhador = match_giveaway.group(1).lower()
        
        if ganhador == NICK:
            log(channel, "🏆 VITÓRIA CONFIRMADA!")
            state["last_win_time"] = agora
            state["entered"] = False
    
            # Valida se o canal é o do streamer específico
            # Se for 'atso_gt', adiciona o #, caso contrário mantém original
            nick_final = f"#{NICK_TO_SEND}" if channel == 'atso_gt' else NICK_TO_SEND
    
            if writer: 
                # Importante: enviamos o 'nick_final' que criamos acima
               asyncio.create_task(delayed_send(writer, channel, nick_final, random.uniform(15, 20)))
    
            return
        else:
            # Se outro ganhou, reseta e tenta entrar no novo sorteio
            if (agora - state["last_entry_attempt"]) > TEMPO_MAX_REPETICAO:
                state["entered"] = False
                cmd = CUSTOM_COMMANDS.get(channel, "!sorteio")
                log(channel, f"🎯 Novo sorteio detectado. Enviando: {cmd}")
                state["last_entry_attempt"] = agora
                if writer: asyncio.create_task(delayed_send(writer, channel, cmd, random.uniform(15, 20)))
            return

    # --- 2. BYPASS DE MENSAGENS FALTANTES (RESTAURADO) ---
    if NICK in msg_low and "faltam" in msg_low and "mensagens válidas" in msg_low:
        m = re.search(r"faltam (\d+)", msg_low)
        num = int(m.group(1)) if m else 1
        log(channel, f"⚠️ Faltam {num} mensagens. Gerando atividade...")
        for i in range(num):
            frase = random.choice(FRASES_ATIVIDADE)
            delay = random.uniform(3.0, 7.0) * (i + 1)
            if writer: asyncio.create_task(delayed_send(writer, channel, frase, delay))
        return

    # --- 3. REENVIO APÓS META (RESTAURADO) ---
    if NICK in msg_low and "atingiu a meta" in msg_low:
        log(channel, "✅ Meta atingida. Entrando no sorteio...")
        cmd = CUSTOM_COMMANDS.get(channel, "!sorteio")
        if writer: asyncio.create_task(delayed_send(writer, channel, cmd, random.uniform(15, 20)))
        return

    # --- 4. CAPTCHA (RESTAURADO) ---
    code = extract_my_code(message)
    if code and code != state["last_code"]:
        cmd_captcha = code if code.isdigit() else f"!{code}"
        log(channel, f"🔢 CAPTCHA IDENTIFICADO: {cmd_captcha}")
        state["last_code"] = code
        state["entered"] = True
        if writer: asyncio.create_task(delayed_send(writer, channel, cmd_captcha, random.uniform(2, 4)))
        return

    # --- 5. CONFIRMAÇÃO DE ENTRADA ---
    if NICK in msg_low and any(s in msg_low for s in ["tá dentro", "confirmado", "validado"]):
        state["entered"] = True
        log(channel, "✔️ Entrada validada.")

async def main():
    while True:
        try:
            reader, writer = await asyncio.open_connection("irc.chat.twitch.tv", 6667)
            # Solicita Tags para ler Comunicados/Notices
            writer.write(f"CAP REQ :twitch.tv/tags twitch.tv/commands\r\n".encode("utf-8"))
            writer.write(f"PASS {TOKEN}\r\n".encode("utf-8"))
            writer.write(f"NICK {NICK}\r\n".encode("utf-8"))
            await writer.drain()

            for channel in STREAMERS:
                writer.write(f"JOIN #{channel}\r\n".encode("utf-8"))
                await writer.drain()
                await asyncio.sleep(0.6)
                log("SISTEMA", f"Monitorando: {channel}")

            while True:
                line_bytes = await reader.readline()
                if not line_bytes: break
                line = line_bytes.decode("utf-8", errors="ignore").strip()

                if line.startswith("PING"):
                    writer.write("PONG :tmi.twitch.tv\r\n".encode("utf-8"))
                    await writer.drain()
                    continue

                # Processamento Universal (Chat + Comunicados)
                match = PATTERN_UNIVERSAL.search(line)
                if match:
                    channel, message = match.group(1).lower(), match.group(2).strip()
                    if f":{NICK}!" not in line.lower(): # Evita responder a si mesmo
                        await processar_linha_comando(channel, message, writer)

        except Exception as e:
            log("SISTEMA", f"Erro: {e}. Reconectando...")
            await asyncio.sleep(5)

if __name__ == "__main__":
    asyncio.run(main())
