# Hagaha Maamulaha Nidaamka – JCA-DPRS

Hagahan waxaa loogu talagalay **Maamulaha Nidaamka** (System Administrator) iyo shaqaalaha IT-ga
ee ka shaqeeya server-ka. Rakibaadda farsamada ee faahfaahsan waxay ku qoran tahay `README.md`.

> Maamulaha wuxuu **arki karaa** xogta oo dhan, laakiin **ma beddeli karo, mana tirtiri karo**
> xog la gudbiyay. Beddel kasta wuxuu maraa habka saxitaanka ee Duqa ansixiyo; tirtir kasta
> wuxuu u baahan yahay laba qof (Maamule + Duqa).

---

## 1. Gelitaanka guddiga maamulka

* Bogga **Maamulka** → **Django admin ↗**, ama si toos ah `https://<host>/admin/`.
* Waxaa looga baahan yahay doorka *admin* iyo MFA (TOTP) la xaqiijiyay.
* Haddii `JCA_ADMIN_IP_ALLOWLIST` la dejiyay, waxaad ka geli kartaa oo keliya IP-yada la oggol yahay.

## 2. Isticmaalayaasha

| Hawl | Sida |
|---|---|
| Abuur isticmaale | Admin → *Users* → *Add*. Dooro **Role**. Sarkaalka degmada waa in loo doortaa **District**. |
| Maamulaha ugu horreeya | `docker compose run --rm backend python manage.py create_user --username admin1 --role admin` |
| Furaha sirta ah | ugu yaraan 12 xaraf; laguma kaydiyo qoraal ahaan (Argon2id). |
| Fur akoon xiran | dooro isticmaalaha → action **Unlock** |
| MFA dib u deji (taleefan lumay) | action **Reset MFA** → isticmaaluhu wuxuu dib u diiwaangelinayaa QR |
| Qof shaqada ka tagay | ka saar **Active** – ha tirtirin (diiwaanka hubinta ayaa u baahan). |

Sarkaal kasta waxaa la siiyaa hal degmo oo keliya. Ha wadaagin akoonnada.

## 3. Xogta tixraaca (Catalog)

* **Districts (Degmooyinka):** magacyada 3-da luqadood, lambarka 1–6, koodhka, `attachment_quota_mb`.
* **Sectors (Waaxyaha)** iyo **Indicators (Tilmaameyaasha):** magac (so/am/en), unug, jihada
  (*higher/lower is better*), isku-darka (SUM / AVG / LAST / MAX), miisaanka, inta jeer
  (maalinle/toddobaadle/bille), qasab ama maya.
* **Targets (Hadafyada):** degmo × tilmaame × muddo (tusaale `EFY2019`, `EQ2019-2`, `EM2019-04`).
  Hadafka sanadlaha ah wuxuu si toos ah u qaybsamaa bilaha iyo rubucyada haddii aan si gaar ah loo dejin.
* Tilmaame aan la isticmaalin **ha tirtirin** – ka saar *active*.

> ❗ Xogta hadda ku jirta waa **tusaale (placeholder)**. Ka hor inta aan la bilaabin, geli
> magacyada rasmiga ah, astaanta (logo), liiska tilmaameyaasha iyo hadafyada ee Xafiiska Duqa bixiyo.

## 4. Dejinta nidaamka (System settings)

| Dejin | Asal |
|---|---|
| Waqtiga kama dambaysta | 18:00 EAT |
| Maalinta toddobaadlaha | Jimce (Friday) |
| Maalmaha shaqada / fasaxyada | Isniin–Jimce; ku dar fasaxyada qaranka |
| Kalandarka asalka ah | Itoobiya (EC) |
| Maalmaha dib-u-gelinta | 7 |
| Isku-dhufashada qiimaha aan caadiga ahayn | 3 × |
| Miisaanka dhibcaha | 0.70 / 0.15 / 0.15 |
| Xadka dhibcaha hooseeya | 60 |

Beddel kasta waxaa lagu qoraa diiwaanka hubinta.

**Qaababka warbixinta (Report templates):** beddel magaca xafiiska, astaanta, qoraalka saxiixa
iyo qoraalka hordhaca ah luqad kasta.

## 5. Habka saxitaanka

1. Sarkaalku wuxuu codsadaa saxitaan (sabab).
2. **Adiga** – bogga **Codsiyada Saxitaanka** → **Dib u fur**.
3. Sarkaalku wuxuu geliyaa qiimayaasha saxda ah.
4. Duqa (ama Ku-xigeenka loo wakiilay) ayaa ansixiya → nooc cusub; kii hore waa la kaydiyaa.

**Tirtirka:** admin-ka ka codso (*Deletion requests*), sabab qor. Duqa ayaa go'aamiya – qofka
codsaday ma ansixin karo.

## 6. Kaydka iyo la socodka

* Bogga **Maamulka** → **Kaydka**: isticmaalka diskiga iyo qoondada lifaaqyada degmo kasta.
* Digniino: disk **70% / 85% / 95%**, qoondada lifaaqa **80%** – waxaa laguu soo diraa iimayl/Telegram.
* Nidaamku habeen kasta wuxuu tirtiraa warbixinnada ka weyn 30 maalmood (kuwa rasmiga ah maya)
  iyo diiwaannada ka weyn 90 maalmood. Xogta ka weyn 2 sano waxaa loo wareejiyaa kayd la cufay
  oo sir ah; soo koobidda (aggregates) way sii jiraan.
* **Diiwaanka hubinta** weligiis lama tirtiro. Riix **Verify hash chain** – haddii uu jabay,
  isla markiiba u sheeg Duqa (waa calaamad faragelin).

## 7. Kaydka nuqulka (backup) iyo soo celinta

| Nooc | Goorma | Muddada la hayo |
|---|---|---|
| Maalinle (incremental) | 00:15, Isniin–Sabti | 30 maalmood |
| Toddobaadle (full) | Axad | 12 toddobaad |
| Bille (pg_dump) | 1-da bisha | 12 bilood |
| Tijaabo soo celin | 2-da bisha | – |

Dhammaan waa sir (GPG AES-256); nuqul saddexaad ayaa loo diraa goob kale (xeerka 3-2-1).

**Tijaabi soo celinta:**

```bash
docker compose exec backup verify-restore.sh
```

Natiijadu waa inay noqotaa `RESTORE TEST PASSED`.

**Soo celin dhab ah (logical):**

```bash
docker compose exec backup restore.sh logical /backups/monthly/<fayl>.dump.gpg jca_dprs_restore
```

Kadib `.env` ku beddel `POSTGRES_DB` oo dib u kici adeegyada. Soo celinta *physical*
(full + incremental) eeg qoraalka sare ee `ops/backup/restore.sh`.

**Soo celinta faylasha (lifaaqyada iyo warbixinnada):** habeen kasta faylasha waxaa loo
koobiyeeyaa `/backups/objects` (horey ayay sir u yihiin). Si aad dib ugu celiso, jooji
adeegyada (`docker compose stop`) kadib:

```bash
docker compose run --rm --no-deps --entrypoint rsync -v jca-dprs_objectdata:/restore backup -a /backups/objects/ /restore/
```

> 🔑 Furaha `JCA_FILE_ENCRYPTION_KEY` iyo `secrets/backup_passphrase` waa in nuqul warqad ah
> lagu hayaa khasnad xiran (laba meelood). La'aantood kaydka lama furi karo.

## 8. Amniga – waxyaabaha maalin kasta / toddobaad kasta

* Eeg digniinaha amniga (gelitaan khaldan, akoonno xiran, `ACCESS_DENIED`).
* Toddobaad kasta: hubi in backup-yadu guuleysteen.
* Bil kasta: cusbooneysii (`git pull`, `docker compose build`, `docker compose up -d`) kadib
  `pip-audit` iyo `npm audit`.
* Ha u dirin furayaasha sirta ah iimayl ama Telegram.

## 9. Cilad bixin

| Calaamad | Tallaabo |
|---|---|
| Qof ma geli karo | Hubi *Active*, *locked until*; isticmaal **Unlock** ama **Reset MFA**. |
| Dashboard-ku ma cusboonaado | Hubi adeegyada `worker` iyo `beat`: `docker compose ps`. Isku-darka iyo dhibcaha waxaa la cusbooneysiiyaa saacad kasta (daqiiqadaha :10 iyo :20). |
| Lifaaqyada waa la diidayaa dhammaan | Hubi adeegga `clamav` (wuxuu xiraa marka uu dhinto). |
| Warbixinta PDF-ku ma soo baxdo | `docker compose logs backend` |
| Diskigu waa buuxsamayaa | Eeg **Kaydka**; tirtir backup-yada duugoobay ee goobta kale; ballaari diskiga. |

## Warbixinta maalinlaha ah ee rasmiga ah (Dakhli, Nabadgelyo, Xaalado degdeg ah)

1. Hal mar oo keliya, geli liiska rasmiga ah:
   `docker compose exec backend python manage.py load_catalog`
   (tilmaamayaashii tijaabada ahaa waa la xirayaa, lama tirtirayo).
2. Bogga **Hadafyada**: geli hadafka hal maalin shaqo ee degmo kasta. Nidaamku wuxuu xisaabinayaa
   toddobaadka, bisha, rubuca iyo sannadka. Sannad cusub haddii aan wax la gelin, kii hore ayaa sii socda.
3. Saraakiisha degmooyinku waxay buuxiyaan 6-da qaybood maalin kasta (bogga **Gudbi Xogta**).
4. Duqa, ku-xigeenka iyo maamulaha: bogga **Warbixinnada Maalinlaha** → dooro taariikh → **Eeg warbixinta** → **Daabac**.
