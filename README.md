# Finanças da Família

Aplicativo Streamlit para acompanhamento das finanças da casa (Google Sheets + Drive).

## Como executar

```bash
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
streamlit run app.py
```

Preencha `.streamlit/secrets.toml` com as credenciais reais antes de executar. **Não publique esse arquivo no GitHub.**

## Publicação no Streamlit Community Cloud

1. Envie todo o conteúdo desta pasta para a raiz do repositório GitHub.
2. Confirme que `app.py`, `assets/style.css` e `assets/style_dark.css` estão no repositório.
3. Em **App settings > Secrets**, configure os mesmos dados do arquivo de exemplo.
4. Faça o deploy apontando para `app.py`.

O carregador de CSS procura primeiro `assets/` e, como compatibilidade, também procura os arquivos na raiz do projeto.

## Estrutura

- `app.py` – telas e navegação.
- `assets/style.css` e `assets/style_dark.css` – identidade visual.
- `google_services.py` – integração Google Sheets e Drive.
- `parsers.py` – importação de OFX, PDF e CSV.
- `.streamlit/secrets.toml.example` – modelo de configuração (sem credenciais reais).
