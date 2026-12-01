# syntax=docker/dockerfile:1
FROM node:22-alpine AS build

WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .

# A URL da API e embutida no bundle em tempo de build (Vite).
# Vazia (padrao): o site chama a API no mesmo dominio, em /api - e assim no
# Easypanel, onde o proxy manda /api para a API e o resto para este Nginx.
# Com a API em outro endereco (docker-compose local), passe a URL completa.
ARG VITE_API_URL=
ENV VITE_API_URL=$VITE_API_URL
RUN npm run build


FROM nginx:1.27-alpine AS runtime

ARG VITE_API_URL=

COPY --from=build /app/dist /usr/share/nginx/html
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY seguranca.conf /tmp/seguranca.conf.template

# A CSP precisa citar a origem da API, que so e conhecida no build.
# envsubst recebe a lista explicita de variaveis para nao tocar em $uri e nos
# demais nomes que o proprio Nginx interpreta.
#
# O grep e o `nginx -t` no fim sao guardas: se a substituicao nao acontecer ou
# a configuracao ficar invalida, o build falha aqui, e nao em producao.
RUN export API_ORIGIN="$VITE_API_URL" \
    && envsubst '${API_ORIGIN}' \
        < /tmp/seguranca.conf.template \
        > /etc/nginx/seguranca.conf \
    && rm -f /tmp/seguranca.conf.template \
    && grep -q "connect-src 'self' $VITE_API_URL" /etc/nginx/seguranca.conf \
    && nginx -t

EXPOSE 80

HEALTHCHECK --interval=30s --timeout=4s --start-period=10s --retries=3 \
    CMD wget -q --spider http://127.0.0.1/ || exit 1

CMD ["nginx", "-g", "daemon off;"]
