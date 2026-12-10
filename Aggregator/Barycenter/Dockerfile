FROM python:3.11-slim
WORKDIR /app
RUN pip install pot
COPY FrameWork /app/FrameWork
RUN pip install /app/FrameWork
COPY Aggregator/Barycenter/barycenter.py .
EXPOSE 8080
# a python PID 1-ként nem reagál a SIGTERM jelre, ezért a leállításhoz SIGINT kell
STOPSIGNAL SIGINT

CMD ["python", "barycenter.py"]
