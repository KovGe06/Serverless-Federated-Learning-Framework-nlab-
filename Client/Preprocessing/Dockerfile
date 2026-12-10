FROM python:3.11-slim

WORKDIR /app

RUN pip install flask requests redis cloudevents

COPY FrameWork /app/FrameWork
RUN pip install /app/FrameWork
COPY DATA/mot_train /app/data/mot_train
COPY DATA/mot_train_var /app/data/mot_train_var
COPY Client/Preprocessing/preprocessor.py .

EXPOSE 8080

# a python PID 1-ként nem reagál a SIGTERM jelre, ezért a leállításhoz SIGINT kell
STOPSIGNAL SIGINT

CMD ["python", "preprocessor.py"]