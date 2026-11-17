
info entreprise : cest une entreprise de traveaux public elle vend des produit pour du b2b et b2c  sont objectif et de automatiser sont site de production de manier profissionnel et

Goal : ameliorer l'architecture et le proccessus cree une ERP qui est scalabe pour tout les besoin de l'entreprise maitenant on ce focus sur le service de beton et de payment 

## Context :
site de production multiple matiere vendu : goudon , beton , gravier ,autre
une architecture de micro service pas encore valide
sytem vise un seul serveur vps avec tout front back + database  parce que pas trop d'utillisateur environ 100 pour tout l'entreprise
faire just le dashboard admin +le premier service pour lancer le project et tester avec les employer

the current system comment il marche
 le premier service cest le service beton : le processuce cest le client vient au site pass par le premier post qui prend la commande apres il passe au second post il faite le payment se second post cest le service ficance il encaisse tou le payment de tout les produit pas just celui du service beton example gravier et goufron ect , apres il revient au premier post pour faire la distributions parce que les client ne prenne pas tout jour la quantite d'un coup donc il  vas la prend en plusieur tranche 

## table qui est  utiliser deja :
pas besoin de garder tout just pour l'example du proccessus  deja utiliser

table command qui est deja utiliser : 
NClient ,nom/prenom, entreprise, Ntelephone, Destination, KM, type de paiement, designation, quantite, nom ADJ, dosage ADJ, Prix/U, prix/pompe, Prix/transport, TotalHT, TotalHTT, obs ,Versement, Date, Agent 

table Client : NClient, Nom/prenom, entreprise,sold,dette, solde min , dette max 


vehicule : Camion/malaxeur = prix/km , pompe giraffe = prix/m3 +prix/km

prix unitaire : prix produit + prix transport + ADJ + Pompe Giraffe

## Service in scope and high priority  :
service Beton 
service Payment
## Suggestions :
Service in scope and high priority  :
service Beton 
service Payment


```
OualiMP/
│
├── apps/
│   ├── web/                  # React + TypeScript
│   ├── api/                  # FastAPi
│   └── industrial-gateway/    # Industrial integration NOt For now Out of scope
│
├── packages/
│   ├── database/             # Prisma + PostgreSQL
│   ├── contracts/            # Shared DTOs / schemas
│   ├── ui/                   # Shared components
│   ├── config/               # Shared configuration
│   └── logger/               # Logging utilities
│
├── infrastructure/
│   ├── docker/
│   ├── monitoring/
│   └── deployment/
│
├── docs/
│   ├── architecture/
│   ├── industrial/
│   ├── database/
│   └── api/
│
└── pnpm-workspace.yaml
```

