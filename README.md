# Finanças da Família — versão multibanco e importação reforçada

Esta versão mantém a interface UX com navegação em carrossel, temas claro/escuro e layout responsivo, e reforça a leitura de CSV consolidado multibanco.

## Melhorias desta versão

- Detecta a instituição por lançamento usando a coluna `Instituição` do CSV.
- Mantém os cartões separados por instituição e identificação do cartão.
- Identifica contas bancárias por instituição, agência e número da conta quando esses campos existem.
- Preserva os sinais dos valores: valores negativos são despesas e positivos são receitas.
- Gera IDs únicos e reproduzíveis para transações repetidas legítimas (mesma data, descrição, valor e conta).
- Mantém compatibilidade dos IDs históricos na primeira ocorrência para reduzir duplicações ao atualizar o aplicativo.
- Mostra a quantidade de lançamentos identificados e o resumo por instituição antes da gravação.
- Grava no Google Sheets em lotes de 200 e consulta os IDs existentes antes de inserir, permitindo retomar após falha parcial sem repetir linhas já gravadas.

## CSV multibanco de referência

O arquivo de referência `Extrato BB.csv` possui 1.128 linhas de dados: 759 Itaú e 369 Banco do Brasil. Uma linha é um registro de controle com valor zero, não uma transação financeira. Portanto, o parser deve identificar 1.127 lançamentos válidos.

## Publicação

Substitua os arquivos do repositório pelos arquivos deste pacote, mantendo os secrets configurados diretamente no Streamlit Cloud. Não publique `.streamlit/secrets.toml`.

## Observação

A gravação depende da disponibilidade e das permissões da planilha Google Sheets configurada no Streamlit Cloud. O parser foi validado com o CSV fornecido; a integração de produção precisa ser confirmada no ambiente publicado.
