# Finanças da Família — UX responsiva

## O que foi ajustado
- Navegação inferior em carrossel horizontal: deslize os módulos para a direita e para a esquerda no celular.
- Todos os módulos existentes foram mantidos no menu: Início, Extrato, Lançar, Análises, Cartões, Metas, Categorias, Regras, Família, Conta e Mais (Lançar aparece para perfis com permissão de edição).
- Tema escuro como padrão, com alternância para tema claro nas Preferências.
- Layout responsivo para celulares, tablets e computadores.
- Importação limitada a 20 MB por arquivo e PDFs limitados a 80 páginas para reduzir risco de travamento.
- A prévia da importação fica guardada na sessão antes de operações externas; falhas ao gravar mostram erro e preservam a prévia.
- O backup no Google Drive continua opcional e não é necessário para gravar lançamentos no Google Sheets.

## Publicar no GitHub pelo iPhone ou computador
1. Baixe e extraia o ZIP.
2. Envie os arquivos mantendo a estrutura de pastas, especialmente `assets/` e `.streamlit/`.
3. Atualize `app.py`, `parsers.py`, `google_services.py`, `style.css`, `style_dark.css`, `requirements.txt` e `README.md`.
4. Faça o commit e aguarde o Streamlit Cloud reiniciar o app.
5. Teste o menu arrastando horizontalmente e faça uma importação pequena primeiro (OFX/CSV ou PDF curto).

## Observação importante sobre login
O Streamlit mantém o login em `st.session_state` durante a sessão ativa. Se o processo do Streamlit reiniciar ou a conexão da sessão for encerrada, a autenticação em memória pode ser perdida e será necessário entrar novamente. Esta atualização evita erros previsíveis de importação/gravação e limita PDFs grandes, mas não implementa autenticação persistente por cookie. Para manter login entre reinicializações, seria necessário adicionar um mecanismo seguro de sessão/token com armazenamento apropriado.

## Segredos
Não envie `.streamlit/secrets.toml` ao GitHub. Configure os segredos diretamente em **Streamlit Cloud → App settings → Secrets**. O arquivo `.streamlit/secrets.toml.example` é apenas um modelo.
