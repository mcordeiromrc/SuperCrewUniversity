# Google Docs via MCP (FastMCP)

O laboratório cria o documento final no Google Docs ao fim da etapa **Finalize**, usando uma ferramenta MCP (FastMCP) executada via stdio.

## Pré-requisitos (Google Cloud)

1) Crie/Selecione um projeto no Google Cloud Console  
2) Ative as APIs:
- Google Docs API
- Google Drive API

3) Crie credenciais OAuth do tipo **Desktop app (Installed)**  
Você vai baixar um JSON com a chave `"installed": { ... }`.

## Variáveis no `.env`

Copie `.env.example` → `.env` e preencha:

- `GOOGLE_CLIENT_ID` (do JSON)
- `GOOGLE_CLIENT_SECRET` (do JSON)
- `GOOGLE_TOKEN_URI` (normalmente `https://oauth2.googleapis.com/token`)
- `GOOGLE_REFRESH_TOKEN` (**não vem no JSON**, precisa gerar via OAuth)
- `GOOGLE_DOCS_FOLDER_ID` (opcional, pasta no Drive)

## Gerar `GOOGLE_REFRESH_TOKEN` (Windows / PowerShell)

### 1) Obter o `code`

Use um `redirect_uri` que exista no seu JSON em `installed.redirect_uris`.
Exemplo comum: `http://localhost`

Abra no navegador (substitua `CLIENT_ID` e ajuste o redirect se necessário):

```
https://accounts.google.com/o/oauth2/v2/auth?client_id=CLIENT_ID&redirect_uri=http%3A%2F%2Flocalhost&response_type=code&scope=https%3A%2F%2Fwww.googleapis.com%2Fauth%2Fdocuments%20https%3A%2F%2Fwww.googleapis.com%2Fauth%2Fdrive.file&access_type=offline&prompt=consent
```

Após aceitar, você será redirecionado para `http://localhost?...` (pode dar erro na página).  
Copie o valor de `code=...` da URL.

### 2) Trocar `code` por `refresh_token`

```powershell
$body = @{
  code = "COLE_O_CODE_AQUI"
  client_id = "SEU_CLIENT_ID"
  client_secret = "SEU_CLIENT_SECRET"
  redirect_uri = "http://localhost"
  grant_type = "authorization_code"
}
Invoke-RestMethod -Method Post -Uri "https://oauth2.googleapis.com/token" -ContentType "application/x-www-form-urlencoded" -Body $body
```

A resposta deve conter `refresh_token`.

Se não vier `refresh_token`:
- revogue o acesso em https://myaccount.google.com/permissions
- repita a autorização com `prompt=consent` (já está na URL)

## Teste rápido (criar um Doc)

Com o `.env` preenchido:

```powershell
.\.venv\Scripts\Activate.ps1
python -c "from dotenv import load_dotenv; load_dotenv(); from tools.mcp_client import MCPStdioToolClient; c=MCPStdioToolClient(); print(c.call_tool('google_docs_create_from_markdown', {'title':'SCU Teste','markdown':'# Teste\n\nDocumento gerado automaticamente.'}).content)"
```

Se estiver ok, você verá `document_id` e `url`.

## Segurança

- `GOOGLE_CLIENT_SECRET` e `GOOGLE_REFRESH_TOKEN` são segredos.
- Nunca comite `.env` (o projeto já ignora via `.gitignore`).
