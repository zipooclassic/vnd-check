# Stage 1: 빌드
FROM node:20-alpine AS builder

WORKDIR /app

# 의존성 설치 (build context = 루트 기준)
COPY service-e-admin/frontend/package*.json ./
RUN npm ci

# 소스 복사 및 빌드
COPY service-e-admin/frontend/ .
RUN npm run build

# Stage 2: Nginx 서빙
FROM nginx:alpine

# 빌드 결과물 복사
COPY --from=builder /app/dist /usr/share/nginx/html

# Nginx 설정 복사 (API 프록시 포함)
COPY service-e-admin/frontend/nginx.conf /etc/nginx/conf.d/default.conf

EXPOSE 80

CMD ["nginx", "-g", "daemon off;"]
