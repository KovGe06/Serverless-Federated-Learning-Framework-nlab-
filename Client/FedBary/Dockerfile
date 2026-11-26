FROM python:3.11-slim

WORKDIR /app
RUN pip install pot
COPY FrameWork /app/FrameWork
RUN pip install /app/FrameWork
COPY Client/FedBary/fedbary.py .
EXPOSE 8080
CMD ["python", "fedbary.py"]
