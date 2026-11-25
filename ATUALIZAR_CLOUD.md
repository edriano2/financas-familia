# Correção: últimas movimentações e opção Só contas

O `FileNotFoundError` vinha da leitura obrigatória de `assets/bb.png` em `bancos.py`. A consulta agora continua com um monograma BB local se o arquivo estiver ausente ou sem permissão de leitura. O logo original continua sendo usado quando disponível.

Para corrigir este erro na instalação existente, substitua apenas **bancos.py** na mesma pasta de **app.py** do repositório publicado. Reinicie o app no Streamlit Cloud após a atualização. Não é preciso alterar a planilha ou os Secrets. Inclua também **assets/bb.png** para exibir o logo original.

O pacote completo conserva as melhorias dos temas e inclui a pasta assets. Os arquivos estão na raiz do ZIP, com app.py e bancos.py lado a lado.

---

# Atualização completa no Streamlit Cloud

Este pacote inclui a revisão da conciliação exclusiva, o painel reorganizado, o logo BB, os detalhes editáveis nos relatórios e o novo menu Mais. Atualize também os novos módulos `bancos.py`, `detalhes_ui.py` e o arquivo `assets/bb.png`. Usuários cadastrados e acessos fica em Mais para o perfil Administrador.

O traceback de importação acontece antes do login. O pacote completo teve a abertura da tela de login testada localmente, sem sessão autenticada e com a leitura de usuários simulada. A mensagem redigida do Cloud não permite confirmar qual função falta no ambiente publicado.

## Como instalar esta correção

1. Extraia este ZIP. Os arquivos já estão na raiz, sem uma pasta intermediária.
2. No repositório que publica o app, substitua o conjunto inteiro pelos arquivos deste pacote: todos os módulos `.py`, `requirements.txt`, a pasta `assets` e `.streamlit/config.toml`. Evite combinar `app.py` novo com `google_services.py` de outro pacote.
3. Mantenha os Secrets já configurados no Streamlit Cloud. Não coloque `.streamlit/secrets.toml` no GitHub. O arquivo `.streamlit/secrets.toml.example` é somente um exemplo.
4. Mantenha `app.py` como arquivo de inicialização, na raiz do repositório, conforme o caminho informado no traceback. Depois da atualização do repositório, reinicie o aplicativo no Cloud.

Se a publicação usa outra pasta como diretório do app, coloque os módulos Python juntos nessa pasta e confira o caminho do arquivo inicial.

## O que foi ajustado

- Foram removidas do `app.py` importações que não eram mais utilizadas, incluindo `salvar_membros_tabela`.
- A inicialização verifica os módulos e as funções exigidas antes de carregar as telas ou acessar o Google. Se houver arquivos incompatíveis, informa o arquivo e as funções ausentes, sem depender de um traceback oculto.
- Uma biblioteca ausente também é identificada, com orientação para atualizar o `requirements.txt`.
- Foram acrescentados testes da tela de login sem sessão autenticada, de `google_services.py` incompatível, de biblioteca ausente e da ausência da antiga função de Membros.

A verificação não substitui a atualização dos arquivos incompatíveis. Ela impede que uma atualização parcial apareça apenas como um erro genérico.

## Caso continue falhando

Copie a linha completa do log que começa com `ImportError:` ou `cannot import name` e o nome do módulo indicado. Não envie os Secrets. Essa linha distingue uma função ausente de um problema em uma biblioteca ou de outro erro de importação.
