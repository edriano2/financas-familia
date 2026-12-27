# Atualização v5 — faturas jan–dez, botão Aplicar e fatura aberta líquida

1. Extraia o ZIP: os arquivos já estão na raiz, sem pasta intermediária (`app.py` na raiz do repositório).
2. Substitua o conteúdo do repositório pelo pacote inteiro. Apague do repo, se ainda existirem: `google_services.py`, arquivos `.pyc` e `financas.db`. O app não usa Google Planilhas/Drive; os dados ficam no SQLite local.
3. Secrets: mantenha o formato `[app_config]` (modelo em `secrets.toml.example`) e as linhas `pluggy_client_id`/`pluggy_refresh_token` só nos Secrets do Streamlit — nunca no GitHub nem no chat. Se o token já foi exposto, reconecte o Pluggy dentro do app para gerar um novo.
4. Depois de publicar, entre como administrador e sincronize o Pluggy (Mais → Atualizar dados bancários) com período cobrindo o ano: a tela Cartões passa a mostrar as faturas mês a mês (vencimento, valor, fonte, total e média do ano). Meses recentes vêm da fatura do banco; meses antigos, do pagamento registrado.
5. Backup: o disco do Streamlit Cloud é efêmero — gere o `backup_sqlite_b64` e cole nos Secrets após importações importantes.

Correções desta versão: histórico de faturas via `get_credit_cards` (bills) + pagamento registrado; filtro de período do Início alcança "Onde você mais gastou", "Últimas movimentações" e o aviso de pagamentos sem vínculo; datas do período acompanham o ano selecionado; seletor de mês com chave estável; opções do Extrato sem valores vazios e com "A Classificar" sempre presente; seletor de mês respeita o padrão ao mudar.

Correções v5: sincronização busca mês a mês o ano todo (antes parava nas transações recentes e jan–jun não vinham) e busca os pagamentos de fatura direto nas contas correntes, independente do período sincronizado; filtro Mês/Período do Início só atualiza ao tocar em **Aplicar**; fatura aberta do mês atual usa o saldo líquido do banco (já com antecipados/pagos abatidos) e mostra compras do ciclo, abatido e a pagar líquido. Depois de publicar, sincronize uma vez para popular jan–jun.
