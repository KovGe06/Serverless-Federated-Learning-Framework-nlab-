FROM python:3.11-slim
WORKDIR /app
RUN pip install flask requests redis
COPY FrameWork /app/FrameWork
RUN pip install /app/FrameWork
COPY Client/Ingress_Gateway/gateway.py .
EXPOSE 8080
CMD ["python", "gateway.py"]