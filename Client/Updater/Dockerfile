FROM python:3.11-slim
WORKDIR /app
RUN pip install flask redis cloudevents
COPY FrameWork /app/FrameWork
RUN pip install /app/FrameWork
COPY Client/Updater/updater.py .
EXPOSE 8080
# a python PID 1-ként nem reagál a SIGTERM jelre, ezért a leállításhoz SIGINT kell
STOPSIGNAL SIGINT

CMD ["python", "updater.py"]