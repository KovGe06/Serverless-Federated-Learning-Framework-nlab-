FROM python:3.11-slim

WORKDIR /app

RUN pip install flask redis cloudevents requests diffprivlib "scikit-learn<1.7"

RUN pip install torch --extra-index-url https://download.pytorch.org/whl/cpu

COPY FrameWork /app/FrameWork
RUN pip install /app/FrameWork

COPY Client/Training/training.py .

EXPOSE 8080

# a python PID 1-ként nem reagál a SIGTERM jelre, ezért a leállításhoz SIGINT kell
STOPSIGNAL SIGINT

CMD ["python", "training.py"]