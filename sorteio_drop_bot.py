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
RULES = load_json("rules.json", {"start_triggers": [], "drop_triggers": [], "win_triggers": [], "others_win_triggers": []})
CUSTOM_COMMANDS = load_json("commands.json", {})

try:
    with open("streamers.txt", encoding="utf-8") as f:
        STREAMERS = [s.strip().lower() for s in f.readlines() if s.strip()]
except: 
    STREAMERS = []

NICK = CONFIG.get("username", "bot").lower()
TOKEN = CONFIG.get("oauth_token", "")
NICK_TO_SEND = CONFIG.get("nick_to_send", "Nick").replace('!', '').replace('#', '').strip()

PATTERN_IRC = re.compile(r":(\w+)!\w+@\w+\.tmi\.twitch\.tv PRIVMSG #(\w+) :(.*)", re.IGNORECASE)

channels_state = {}
TEMPO_MAX_REPETICAO = 600  
COOLDOWN_POS_VITORIA = 30  

# Frases para bypass de "mensagens válidas"
FRASES_ATIVIDADE = [
    "opaaa", "gogo", "bora la", "sai zebra", "kkkk","aaaaa", "bbbb", "ai bb", "cccc", "uppppp", 
    "sorte", "agora vai", "vamoooo", "up", "go", "salve", "nice", "aaaaaaa", "bbbbbbbbbb", "ccccccccc"
]

def log(channel, msg):
    print(f"[{time.strftime('%H:%M:%S')}] #{channel}: {msg}")

def check_regex_list(msg, regex_list):
    for pattern in regex_list:
        p = pattern.replace("{nick}", NICK)
        if re.search(p, msg, re.IGNORECASE): 
            return True
    return False

def extract_my_code(msg: str):
    msg_low = msg.lower()
    # Limpa caracteres de pontuação comuns que ficam colados nos números
    clean_msg = msg_low.replace("?", "").replace("!", "").replace(":", "").replace(",", "")
    
    BLACKLIST_CODES = [NICK_TO_SEND.lower(), "seunick", "nick", "sorteio", "start", "confirmar", "twójnick", "twojnick", "twój"]

    # 1. Captcha padrão !ABC123 (Comando)
    pattern_cmd = rf"@{re.escape(NICK)}.*!([^\s|]+)"
    match_cmd = re.search(pattern_cmd, msg, re.IGNORECASE)
    if match_cmd:
        code = match_cmd.group(1).strip().rstrip('.!?,:;)]}')
        if code.lower() not in BLACKLIST_CODES and any(c.isalnum() for c in code):
            return code

    # 2. Captcha Matemático (Melhorado para o caso darcherman)
    # Verifica se o seu nick foi mencionado
    if NICK in msg_low:
        # Normaliza operadores comuns
        norm = clean_msg.replace("dividido por", "/").replace("vezes", "x").replace("mais", "+").replace("menos", "-")
        
        # Regex busca: [Espaço opcional] Número [Espaço opcional] Operador [Espaço opcional] Número
        # Exemplo: "6 + 7", "6+7", "6 x 8"
        math_match = re.search(r"(\d+)\s*([\+\-–—\*x×/÷])\s*(\d+)", norm)
        
        if math_match:
            a, op, b = int(math_match.group(1)), math_match.group(2), int(math_match.group(3))
            res = None
            if op == "+": res = a + b
            elif op in ["-", "–", "—"]: res = a - b
            elif op in ["*", "x", "×", "x"]: res = a * b
            elif op in ["/", "÷"]: res = a // b if b != 0 else None
            
            if res is not None:
                log("SISTEMA", f"🧠 Cálculo resolvido: {a} {op} {b} = {res}")
                return str(res)
                
    return None

async def send(writer, channel, message):
    try:
        writer.write(f"PRIVMSG #{channel} :{message}\r\n".encode("utf-8"))
        await writer.drain()
    except: 
        pass

async def delayed_send(writer, channel, cmd, delay):
    await asyncio.sleep(delay)
    await send(writer, channel, cmd)
    log(channel, f"📤 Comando enviado: {cmd}")

# =========================
# PROCESSAMENTO DE MENSAGENS
# =========================
async def processar_linha_comando(channel, message, writer=None):
    msg_low, agora = message.lower(), time.time()
    
    if channel not in channels_state:
        channels_state[channel] = {
            "last_action_time": 0, 
            "last_entry_attempt": 0, 
            "last_win_time": 0,
            "entered": False, 
            "last_code": ""
        }
    state = channels_state[channel]

    # --- NOVO: VALIDAÇÃO DE MENSAGENS FALTANTES (SPAM) ---
    if NICK in msg_low and ("faltam" in msg_low and "mensagens válidas para participar" in msg_low):
        m = re.search(r"faltam (\d+)", msg_low)
        num_mensagens = int(m.group(1)) if m else 1
        log(channel, f"⚠️ Faltam {num_mensagens} mensagens. Enviando interações aleatórias...")
        
        for i in range(num_mensagens):
            frase = random.choice(FRASES_ATIVIDADE)
            # Envia com delays variados para não parecer bot
            delay_spam = random.uniform(3.0, 7.0) * (i + 1)
            if writer: asyncio.create_task(delayed_send(writer, channel, frase, delay_spam))
        return

    # --- NOVO: REENVIO APÓS META ATINGIDA ---
    if NICK in msg_low and "atingiu a meta e já pode participar" in msg_low:
        log(channel, "✅ Meta de mensagens atingida. Tentando entrar no sorteio...")
        cmd_reentry = CUSTOM_COMMANDS.get(channel, "!sorteio")
        if writer: asyncio.create_task(delayed_send(writer, channel, cmd_reentry, random.uniform(8, 15)))
        return

    # 1. CAPTCHA (Prioridade Máxima)
    code = extract_my_code(message)
    if code and code != state["last_code"]:
        delay = random.uniform(2.0, 4.0)
        cmd_captcha = code if code.isdigit() else f"!{code}"
        log(channel, f"🔢 CAPTCHA: {cmd_captcha} detectado.")
        state["last_code"] = code
        state["entered"] = True
        if writer: asyncio.create_task(delayed_send(writer, channel, cmd_captcha, delay))
        return 

    # 2. VITÓRIA PRÓPRIA
    if check_regex_list(message, RULES["win_triggers"]) and NICK in msg_low:
        log(channel, "🏆 VITÓRIA IDENTIFICADA!")
        if any(x in msg_low for x in ["!seunick", "!nick"]):
            cmd_win = f"!{NICK_TO_SEND}"
        elif any(x in msg_low for x in ["!TwójNick","swój nick z gry w postaci"]):
            cmd_win = f"!{NICK_TO_SEND}"
        elif any(x in msg_low for x in ["#seunick", "#nick"]):
            cmd_win = f"#{NICK_TO_SEND}"
        else:
            cmd_win = NICK_TO_SEND
        
        state["entered"] = False
        state["last_entry_attempt"] = agora 
        state["last_win_time"] = agora      
        state["last_code"] = ""
        
               
        if writer: 
            asyncio.create_task(delayed_send(writer, channel, cmd_win, random.uniform(10, 20)))
        return 

    # 3. CONFIRMAÇÃO DE ENTRADA
    if NICK in msg_low and any(s in msg_low for s in ["tá dentro", "confirmado", "validado", "entrada confirmada"]):
        state["entered"] = True
        log(channel, "✔️ Entrada validada pelo bot do streamer.")
        return

    # 4. GATILHOS DE ATIVIDADE
    is_start = check_regex_list(message, RULES["start_triggers"])
    is_drop = check_regex_list(message, RULES["drop_triggers"])
    is_other_win = check_regex_list(message, RULES.get("others_win_triggers", []))
    alguem_entrou = any(x in msg_low for x in ["tá dentro do sorteio", "[👤1x]✅", "[👤2x]✅", "entrou no sorteio", "participando", "se a unido al sorteo exitosamente", "đã điểm danh thành công hôm nay", "bierzesz udział w losowaniu", "Powodzenia"])

    if (agora - state["last_win_time"]) < COOLDOWN_POS_VITORIA:
        return

    tipo_atividade = None
    if is_drop: tipo_atividade = "DROP NICK"
    elif is_start: tipo_atividade = "NOVO SORTEIO"
    elif is_other_win: tipo_atividade = "VITÓRIA DE TERCEIRO"
    elif alguem_entrou: tipo_atividade = "MOVIMENTAÇÃO NO CHAT"
    
    if is_other_win and state["entered"]:
        log(channel, "🏁 Outro ganhou. Status resetado.")
        state["entered"] = False

    if tipo_atividade and not state["entered"]:
        tempo_desde_ultimo = agora - state["last_entry_attempt"]
        if tempo_desde_ultimo > TEMPO_MAX_REPETICAO:
            if is_drop:
                prefixo = "#" if any(x in msg_low for x in ["#seunick", "#nick"]) else "!"
                cmd = f"{prefixo}{NICK_TO_SEND}"
            else:
                cmd = CUSTOM_COMMANDS.get(channel, "!sorteio")

            log(channel, f"🎁 Atividade: {tipo_atividade}, {cmd}")
            state["last_entry_attempt"] = agora
            if writer: asyncio.create_task(delayed_send(writer, channel, cmd, random.uniform(35, 50)))

    # 5. RESET TOTAL
    if any(x in msg_low for x in ["evento encerrado", "prêmios entregues", "finalizado"]):
        state["entered"] = False
        state["last_entry_attempt"] = 0
        state["last_win_time"] = 0
        state["last_code"] = ""
        log(channel, "🔄 Reset Geral.")

async def main():
    while True:
        try:
            reader, writer = await asyncio.open_connection("irc.chat.twitch.tv", 6667)
            writer.write(f"PASS {TOKEN}\r\n".encode("utf-8"))
            writer.write(f"NICK {NICK}\r\n".encode("utf-8"))
            await writer.drain()

            for channel in STREAMERS:
                writer.write(f"JOIN #{channel}\r\n".encode("utf-8"))
                await writer.drain()
                log("SISTEMA", f"Monitorando: {channel}")

            while True:
                line_bytes = await reader.readline()
                if not line_bytes: break
                line = line_bytes.decode("utf-8", errors="ignore").strip()

                if line.startswith("PING"):
                    writer.write("PONG :tmi.twitch.tv\r\n".encode("utf-8"))
                    await writer.drain()
                    continue

                match = PATTERN_IRC.search(line)
                if match:
                    user, channel, message = match.group(1).lower(), match.group(2).lower(), match.group(3).strip()
                    if user != NICK:
                        await processar_linha_comando(channel, message, writer)

        except Exception as e:
            log("SISTEMA", f"Erro: {e}. Reconectando...")
            await asyncio.sleep(5)

if __name__ == "__main__":
    asyncio.run(main())
