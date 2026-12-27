# Atualização v3 — faturas do Pluggy na tela Cartões + filtros corrigidos

1. Extraia o ZIP: os arquivos já estão na raiz, sem pasta intermediária (`app.py` na raiz do repositório).
2. Substitua o conteúdo do repositório pelo pacote inteiro. Apague do repo, se ainda existirem: `google_services.py`, arquivos `.pyc` e `financas.db`. O app não usa Google Planilhas/Drive; os dados ficam no SQLite local.
3. Secrets: mantenha o formato `[app_config]` (modelo em `secrets.toml.example`) e as linhas `pluggy_client_id`/`pluggy_refresh_token` só nos Secrets do Streamlit — nunca no GitHub nem no chat. Se o token já foi exposto, reconecte o Pluggy dentro do app para gerar um novo.
4. Depois de publicar, entre como administrador e sincronize o Pluggy (Mais → Atualizar dados bancários) com período cobrindo o ano: a tela Cartões passa a mostrar as faturas mês a mês (vencimento, valor, fonte, total e média do ano). Meses recentes vêm da fatura do banco; meses antigos, do pagamento registrado.
5. Backup: o disco do Streamlit Cloud é efêmero — gere o `backup_sqlite_b64` e cole nos Secrets após importações importantes.

Correções desta versão: histórico de faturas via `get_credit_cards` (bills) + pagamento registrado; filtro de período do Início alcança "Onde você mais gastou", "Últimas movimentações" e o aviso de pagamentos sem vínculo; datas do período acompanham o ano selecionado; seletor de mês com chave estável; opções do Extrato sem valores vazios e com "A Classificar" sempre presente; seletor de mês respeita o padrão ao mudar.
