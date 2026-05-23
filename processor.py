
import os
import re
import json
import requests
from pathlib import Path
from PIL import Image
from datetime import datetime
import anthropic

# ─── CONFIGURAÇÃO ───────────────────────────────────────
FLEXFLOW_API_URL = "http://localhost:3000/api/gateway"
FLEXFLOW_API_KEY = "flexflow_secret_2026"
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "")
PASTA_CLIENTES = r"C:\FlexFlow\Clientes"

client_ai = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)

# ─── FUNÇÕES PRINCIPAIS ─────────────────────────────────

def processar_conversa(pasta_exportada: str):
    pasta = Path(pasta_exportada)
    
    chat_file = encontrar_chat_txt(pasta)
    if not chat_file:
        print("❌ Ficheiro .txt não encontrado")
        return
    
    print(f"✅ Conversa encontrada: {chat_file.name}")
    
    with open(chat_file, 'r', encoding='utf-8') as f:
        texto_conversa = f.read()
    
    print("🤖 A analisar conversa com Claude...")
    
    dados = extrair_dados_com_claude(texto_conversa)
    if not dados:
        print("❌ Não foi possível extrair dados")
        return
    
    print(f"\n📋 Dados extraídos:")
    print(f"   Nome:     {dados.get('nome', 'N/A')}")
    print(f"   NIF:      {dados.get('nif', 'N/A')}")
    print(f"   Telefone: {dados.get('telefone', 'N/A')}")
    print(f"   Serviços: {dados.get('servicos', [])}")
    print(f"   Resumo:   {dados.get('resumo', 'N/A')}")
    print(f"   Urgente:  {dados.get('urgente', False)}")
    
    confirmacao = input("\n✋ Confirmar criação? (s/n): ")
    if confirmacao.lower() != 's':
        print("❌ Cancelado")
        return
    
    print("\n🔄 A criar cliente no FlexFlow...")
    resultado_cliente = criar_cliente_flexflow(dados)
    if not resultado_cliente:
        return
    
    client_id = resultado_cliente['client']['id']
    client_name = dados.get('nome', 'cliente')
    action = resultado_cliente.get('action', '')
    
    if action == 'client_already_exists':
        print(f"ℹ️  Cliente já existe: {client_name}")
    else:
        print(f"✅ Cliente criado: {client_name}")
    
    if dados.get('servicos'):
        print("🔄 A criar processo...")
        criar_processo_flexflow(client_id, dados)
        print("✅ Processo criado com registo financeiro")
    
    print("🔄 A guardar histórico da conversa...")
    guardar_conversa_flexflow(client_id, texto_conversa, dados.get('resumo', ''))
    print("✅ Conversa guardada")
    
    pasta_cliente = criar_pasta_cliente(client_name, client_id)
    print(f"✅ Pasta criada: {pasta_cliente}")
    
    # Guarda o texto da conversa localmente
    conversa_local = Path(pasta_cliente) / 'Conversas' / 'whatsapp_export.txt'
    with open(conversa_local, 'w', encoding='utf-8') as f:
        f.write(texto_conversa)
    print("✅ Conversa guardada localmente")
    
    imagens = encontrar_imagens(pasta)
    if imagens:
        print(f"🔄 A processar {len(imagens)} imagem(ns)...")
        processar_imagens(imagens, pasta_cliente)
        print("✅ Documentos convertidos para PDF")
    
    print(f"\n🎉 Concluído! {client_name} processado com sucesso.")


def encontrar_chat_txt(pasta: Path):
    for ficheiro in pasta.iterdir():
        if ficheiro.suffix == '.txt':
            return ficheiro
    return None


def extrair_dados_com_claude(texto: str) -> dict:
    texto_limitado = texto[:8000] if len(texto) > 8000 else texto
    
    prompt = f"""Analisa esta conversa de WhatsApp de um escritório de advocacia especializado em imigração em Portugal.

Extrai os dados em formato JSON com estes campos:
- nome: nome completo do cliente (string ou null)
- nif: número de identificação fiscal português 9 dígitos (string ou null)
- telefone: número de telefone (string ou null)
- email: email se mencionado (string ou null)
- nacionalidade: país de origem (string ou null)
- servicos: array com códigos dos serviços pedidos. Códigos disponíveis:
  NIF, ATI, TMF, NISS, FAT, AIMA_IND, SAI_VOL, PASS, AIMA_AC, AIMA_EST, AIMA_RF, AR_2VIA, AR_REN, REC_VERDE, IRS, IRS_CONJ, TRIM_FIN, TRIM_SS, VISTO_EST, VISTO_CT
- resumo: resumo do pedido em 1-2 frases
- urgente: true se o caso parece urgente, false caso contrário

Responde APENAS com JSON válido. Sem texto adicional. Sem markdown.

CONVERSA:
{texto_limitado}"""

    try:
        message = client_ai.messages.create(
            model="claude-opus-4-5",
            max_tokens=1024,
            messages=[{"role": "user", "content": prompt}]
        )
        
        resposta = message.content[0].text.strip()
        resposta = resposta.replace('```json', '').replace('```', '').strip()
        return json.loads(resposta)
        
    except Exception as e:
        print(f"❌ Erro no Claude: {e}")
        return None


def criar_cliente_flexflow(dados: dict) -> dict:
    payload = {
        "action": "create_client",
        "data": {
            "full_name": dados.get('nome'),
            "phone": dados.get('telefone'),
            "nif": dados.get('nif'),
            "email": dados.get('email'),
            "notes": dados.get('resumo')
        }
    }
    
    try:
        response = requests.post(
            FLEXFLOW_API_URL,
            json=payload,
            headers={
                "x-api-key": FLEXFLOW_API_KEY,
                "Content-Type": "application/json"
            }
        )
        resultado = response.json()
        if resultado.get('success'):
            return resultado
        else:
            print(f"❌ Erro: {resultado}")
            return None
    except Exception as e:
        print(f"❌ Erro na API: {e}")
        return None


def criar_processo_flexflow(client_id: str, dados: dict):
    payload = {
        "action": "create_case",
        "data": {
            "client_id": client_id,
            "service_codes": dados.get('servicos', []),
            "notes": dados.get('resumo', ''),
            "start_date": datetime.now().strftime('%Y-%m-%d')
        }
    }
    
    try:
        requests.post(
            FLEXFLOW_API_URL,
            json=payload,
            headers={
                "x-api-key": FLEXFLOW_API_KEY,
                "Content-Type": "application/json"
            }
        )
    except Exception as e:
        print(f"❌ Erro ao criar processo: {e}")


def guardar_conversa_flexflow(client_id: str, texto: str, resumo: str):
    payload = {
        "action": "save_conversation",
        "data": {
            "client_id": client_id,
            "raw_text": texto,
            "summary": resumo,
            "source": "whatsapp",
            "exported_at": datetime.now().isoformat()
        }
    }
    
    try:
        requests.post(
            FLEXFLOW_API_URL,
            json=payload,
            headers={
                "x-api-key": FLEXFLOW_API_KEY,
                "Content-Type": "application/json"
            }
        )
    except Exception as e:
        print(f"❌ Erro ao guardar conversa: {e}")


def criar_pasta_cliente(nome: str, client_id: str) -> str:
    nome_limpo = re.sub(r'[<>:"/\\|?*]', '', nome).strip()
    pasta_cliente = Path(PASTA_CLIENTES) / f"{nome_limpo}_{client_id[:8]}"
    
    for sub in ['Documentos', 'Conversas', 'Contratos']:
        (pasta_cliente / sub).mkdir(parents=True, exist_ok=True)
    
    return str(pasta_cliente)


def encontrar_imagens(pasta: Path) -> list:
    extensoes = ['.jpg', '.jpeg', '.png', '.webp']
    return [f for f in pasta.iterdir() if f.suffix.lower() in extensoes]


def processar_imagens(imagens: list, pasta_cliente: str):
    pasta_docs = Path(pasta_cliente) / 'Documentos'
    
    for i, imagem_path in enumerate(imagens, 1):
        try:
            img = Image.open(imagem_path)
            if img.mode in ('RGBA', 'P'):
                img = img.convert('RGB')
            
            nome_pdf = f"documento_{i:02d}_{imagem_path.stem}.pdf"
            img.save(str(pasta_docs / nome_pdf), 'PDF', resolution=150)
            print(f"   ✅ {imagem_path.name} → {nome_pdf}")
        except Exception as e:
            print(f"   ❌ Erro em {imagem_path.name}: {e}")


# ─── ENTRADA ────────────────────────────────────────────

if __name__ == "__main__":
    print("=" * 50)
    print("  FlexFlow — Processador WhatsApp")
    print("=" * 50)
    
    pasta = input("\n📁 Arrasta a pasta exportada aqui e carrega Enter: ").strip().strip('"')
    
    if not os.path.exists(pasta):
        print(f"❌ Pasta não encontrada: {pasta}")
    else:
        processar_conversa(pasta)