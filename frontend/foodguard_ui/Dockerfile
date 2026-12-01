FROM node:22-alpine

WORKDIR /app

COPY frontend/foodguard_ui/package.json frontend/foodguard_ui/package-lock.json ./
RUN npm ci

COPY frontend/foodguard_ui ./
ARG VITE_API_BASE_URL=http://localhost:8000/api
ENV VITE_API_BASE_URL=${VITE_API_BASE_URL}
RUN npm run build

CMD ["npm", "run", "preview", "--", "--host", "0.0.0.0", "--port", "4173"]
