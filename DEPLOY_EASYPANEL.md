# Publicar no Easypanel (VPS Hostinger)

Passo a passo para subir a Jornada da Qualidade num Easypanel que já está
instalado e com um domínio apontado para a VPS. Em todo este guia,
`sdq.exemplo.com.br` é um **exemplo**: troque pelo seu domínio.

A produção começa com o **banco vazio**. As 29 perguntas da SDQ26 ficam no
próprio código (`backend/app/conteudo/sdq26/`) e entram por comando, no
passo 6. Nenhuma conta, resposta ou senha de teste vai para a produção.

> **Antes de tudo: o repositório no GitHub precisa ser privado.** Os arquivos
> das perguntas têm os gabaritos. Num repositório público, qualquer pessoa vê
> as respostas certas antes de jogar. Para mudar: GitHub › repositório ›
> Settings › Danger Zone › Change visibility › Private.

## Como fica

```
https://sdq.exemplo.com.br/       →  serviço web  (Nginx com o site, porta 80)
https://sdq.exemplo.com.br/api/…  →  serviço api  (FastAPI, porta 8000)
                                        │
                                        └─ serviço db (PostgreSQL, só rede interna)
```

Um domínio só. O site chama a API no mesmo endereço, então não há CORS entre
domínios e o cookie de sessão funciona sem ajuste extra.

## 1. Projeto e conexão com o GitHub

1. No Easypanel, crie um projeto, por exemplo `sdq`.
2. Em **Settings › GitHub**, conecte a conta que tem acesso ao repositório
   privado (o Easypanel pede um token do GitHub). Sem isso, ele não enxerga
   repositório privado.

## 2. Banco de dados

1. No projeto, **+ Service › Postgres**. Nome: `db`.
2. Deixe o Easypanel gerar a senha.
3. Na aba do serviço, copie a **Internal Connection URL**. Ela começa com
   `postgres://`. Você vai usá-la no próximo passo trocando o começo para
   `postgresql+psycopg://` (o resto fica igual).

## 3. API

1. **+ Service › App**. Nome: `api`.
2. **Source**: GitHub, repositório `informaticamallory/semana-qualidade`,
   branch `main`, **Build Path** `/backend`.
3. **Build**: Dockerfile (o caminho padrão `Dockerfile` serve).
4. **Environment** — cole e preencha:

   ```
   APP_ENV=production
   DATABASE_URL=postgresql+psycopg://...   (a URL interna do passo 2, com o prefixo trocado)
   SECRET_KEY=                              (gere: veja abaixo)
   BASE_RH_CHAVE=                           (gere outra, diferente da SECRET_KEY)
   COOKIE_SECURE=true
   COOKIE_SAMESITE=lax
   CORS_ORIGINS=https://sdq.exemplo.com.br
   STORAGE_DIR=/app/storage
   TIMEZONE=America/Sao_Paulo
   ```

   Para gerar cada chave, em qualquer computador com Python:

   ```powershell
   python -c "import secrets; print(secrets.token_hex(32))"
   ```

   Guarde as duas chaves num cofre de senhas. **Trocar a `BASE_RH_CHAVE`
   depois obriga a importar a base do RH de novo.** Com `APP_ENV=production`,
   a API se recusa a subir se faltar alguma delas ou se o cookie não for
   seguro — de propósito.

5. **Mounts › Add Volume Mount**: nome `storage`, caminho `/app/storage`.
   É onde ficam as fotos do perfil. Use *Volume*, não *Bind*: o volume nasce
   com a permissão certa para o usuário da API.
6. **Domains › Add Domain**: host `sdq.exemplo.com.br`, **path `/api`**,
   porta `8000`, HTTPS ligado. Se aparecer a opção de remover o prefixo do
   caminho (*strip path*), deixe **desligada**: as rotas da API já começam
   com `/api`.
7. **Deploy**. Ao subir, a API aplica as migrações do banco sozinha. No log,
   procure `Aplicando migracoes...` e depois `Application startup complete`.

## 4. Site

1. **+ Service › App**. Nome: `web`.
2. **Source**: o mesmo repositório e branch, **Build Path** `/frontend`.
3. **Build**: Dockerfile. **Não** defina `VITE_API_URL`: vazio é o que faz o
   site chamar a API no mesmo domínio.
4. **Domains › Add Domain**: host `sdq.exemplo.com.br`, path `/`, porta `80`,
   HTTPS ligado.
5. **Deploy**.

Confira: `https://sdq.exemplo.com.br/api/health` responde, e
`https://sdq.exemplo.com.br/` abre a tela de entrada.

## 5. Primeiro administrador

No serviço `api`, abra o **Console** (terminal do container) e rode:

```bash
python -m app.cli criar-admin
```

Ele pergunta a matrícula (por exemplo `ADMIN`), o nome e a senha. A senha não
aparece na tela e precisa ser forte. Esse é o único jeito de criar o primeiro
administrador: não existe conta pronta no código.

## 6. Setores, turnos, campanha e perguntas

Ainda no Console da `api`:

```bash
python -m app.cli seed-basico
python -m app.cli criar-campanha-2026 --inicio AAAA-MM-DD --gestor ADMIN
```

- `seed-basico` cria os turnos **1º Turno, 2º Turno, 3º Turno e Comercial** e
  os setores padrão. Não cria o turno Administrativo. **Sem turnos, ninguém
  conclui o primeiro acesso** ("Selecione um turno válido").
- **Se a Base do RH já foi importada**, não rode o `seed-basico`: os setores
  padrão ("Engenharia", "Comercial"…) entrariam ao lado dos do RH
  ("ENGENHARIA", "COMERCIAL"…), duplicados. Crie só os turnos:

  ```bash
  python -c "from app.db.session import SessionLocal; from app.models.organizacao import Turno; from app.cli import TURNOS_PADRAO; from sqlalchemy import select; db=SessionLocal(); [db.add(Turno(nome=n, ativo=True)) for n in TURNOS_PADRAO if db.scalar(select(Turno).where(Turno.nome==n)) is None]; db.commit(); print([t.nome for t in db.scalars(select(Turno))])"
  ```
- `criar-campanha-2026` cria a campanha em rascunho, com as seis estações a
  partir da data de `--inicio`, e mostra o **id** da campanha no fim. As datas
  podem ser mudadas depois na tela **Estações › Calendário**.

Com o id mostrado, carregue as perguntas:

```bash
python -m app.cli carregar-estacoes-sdq26 --campanha 1
```

São as mesmas 29 perguntas que estão em uso no ambiente de teste. Elas entram
publicadas, mas a campanha continua em rascunho até você publicá-la.

## 7. Pelo sistema, já logado como administrador

1. **Base do RH** — importe a planilha do RH (CSV ou Excel). Marque a opção de
   criar os setores que faltarem.
2. **Áreas e Setores** — crie as áreas (Administrativo, Fábrica, Logística…) e
   ligue cada setor à sua área. Sem isso, o ranking por área fica vazio.
3. **Estações › Perguntas e teste** — percorra cada estação em
   **Testar a estação** (não grava nada).
4. **Campanhas** — confira as datas, publique.
5. Faça um primeiro acesso com uma matrícula real da base e troque a foto do
   perfil: isso confirma que o cadastro e o volume de fotos funcionam.

## Decisão pendente: limite de tentativas por rede

O primeiro acesso bloqueia por 15 minutos um **endereço IP** que errar a data
de nascimento ou o CPF 30 vezes (`CADASTRO_MAX_TENTATIVAS_IP=30`). Se a maior
parte do pessoal entrar pelo Wi-Fi da empresa, todos saem pelo mesmo IP, e 30
erros somados de pessoas diferentes bloqueiam a rede inteira. Nesse caso,
acrescente na API algo como `CADASTRO_MAX_TENTATIVAS_IP=300`. O limite por
matrícula (`CADASTRO_MAX_TENTATIVAS=5`) continua protegendo cada pessoa.

## Atualizar depois

Envie as mudanças para a branch `main` e clique em **Deploy** nos serviços
`api` e `web` (ou ligue o *Auto Deploy* do Easypanel). As migrações novas são
aplicadas sozinhas quando a API sobe. O banco e as fotos ficam nos volumes e
não são apagados num deploy.

**Backup:** o serviço Postgres do Easypanel tem a aba *Backups*. Configure
antes de abrir para o pessoal.
