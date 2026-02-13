import asyncio
import sys
import time
from sorteio_drop_bot import processar_linha_comando, NICK, NICK_TO_SEND

async def monitor_input():
    loop = asyncio.get_event_loop()
    print(f"\n--- SIMULADOR REAL-TIME (Nick: {NICK}) ---")
    print("Digite: canal mensagem")
    print("Exemplo: djzexy SORTEIO EM ABERTO\n")
    
    while True:
        # O run_in_executor impede que o input trave os logs do bot
        entrada = await loop.run_in_executor(None, sys.stdin.readline)
        entrada = entrada.strip()
        
        if not entrada or " " not in entrada:
            continue
            
        canal, msg = entrada.split(" ", 1)
        canal = canal.lower().replace("#", "")
        
        # Chama a função EXATA do seu bot principal
        # Passamos writer=None para ele não tentar enviar de verdade para a Twitch
        resultado = await processar_linha_comando(canal, msg, writer=None)
        
        if resultado:
            print(f"\n📢 [LOG]: O bot reagiu! Enviará: '{resultado}' em alguns segundos...")
        else:
            print(f"✔️ [LOG]: Mensagem processada (Nenhuma ação imediata)")

async def main():
    await monitor_input()

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
