## Build

Előszőr ezt a scriptet kell futatni ami létrehozza a Kubernetes cluster-t:
```bash
**./build/build-clusterss.sh**
```
Ezután telepíteni kell a knative service-ket, evening function
```bash
**./build/install-knative.sh**
```
Végül deployelni kell az alkalmazást:
```bash
**./build/deploy.sh**
```
