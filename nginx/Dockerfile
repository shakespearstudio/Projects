FROM nginx:1.27-alpine

COPY nginx.conf /etc/nginx/nginx.conf

# 前端静态资源会通过 docker-compose volumes 挂载进来
# 这里保留默认目录即可
EXPOSE 80
