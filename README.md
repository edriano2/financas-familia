# Finanças da Família

App Streamlit para acompanhar as finanças da casa (Google Sheets + Drive).

## Como rodar
```
pip install -r requirements.txt
cp .streamlit/secrets.toml.example .streamlit/secrets.toml   # preencha os dados
streamlit run app.py
```

## Estrutura
- `app.py` – telas e navegação (Início, Extrato, Lançar, Análises, Mais)
- `assets/style.css` e `style_dark.css` – identidade visual (roxo, estilo Nubank)
- `google_services.py` – leitura/gravação no Google Sheets e Drive
- `parsers.py` – importação de OFX, PDF e CSV
