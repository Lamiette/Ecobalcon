# Pinterest EcoBalcon

Deux épingles Pinterest et deux publications Instagram en français par semaine, mardi et samedi
à 18 h 30 (heure de Paris). Instagram @eco_balcon est géré via le même compte Buffer ; ses
visuels sont adaptés au fil (1 080 × 1 350) et accompagnés d’une légende spécifique.
Le paramètre `instagram` de `run-request.json` permet d’arrêter de remplir la file Instagram
sans arrêter Pinterest. Les publications déjà programmées sont à gérer séparément dans Buffer.
GitHub Actions prépare les deux prochains créneaux, et Buffer les publie même si le PC est éteint.
Aucun abonnement ni API d’IA nécessaire. Les articles viennent du sitemap EcoBalcon ; la
saison et les 120 derniers jours de l’historique Buffer filtrent les sujets. Les liens UTM
permettent de mesurer les visites dans GA4. Les visuels sont des cartes 1 000 × 1 500 ;
les photos ne sont utilisées que si elles figurent explicitement dans editorial.json avec leur source.
Privilégier la photo en plein cadre pour l’inspiration et une fiche illustrée pour un conseil pratique :
texte court, composition adaptée au sujet et palettes variées. Les champs `visual_title`, `visual_motif`
et `visual_steps` permettent de soigner la fiche d’un article sans surcharger le titre public.
Prévisualiser séparément le Pin vertical et le post Instagram 4:5 avant une modification du moteur.

## Une seule configuration
1. [Connecter Pinterest EcoBalcon dans Buffer](https://publish.buffer.com/settings/channels).
2. [Créer une clé Buffer](https://publish.buffer.com/settings/api) pour un an. Donner les droits
   de lecture du compte, lecture/écriture des publications et écriture des médias. Ajouter la clé
   directement dans [les secrets Actions](https://github.com/Lamiette/Ecobalcon/settings/secrets/actions)
   du dépôt, sous le nom **BUFFER_API_KEY**. Ne jamais la copier dans un fichier, un commit ou un chat.
3. Dans [Pinterest EcoBalcon](https://github.com/Lamiette/Ecobalcon/actions/workflows/ecobalcon-pinterest.yml),
   lancer **draft**. Cela ne publie rien. Le test doit confirmer le tableau, le visuel et le lien.
4. Si le test passe, ajouter la [variable Actions](https://github.com/Lamiette/Ecobalcon/settings/variables/actions)
   **PINTEREST_ENABLED** = **true** et lancer **publish** pour remplir les deux premiers créneaux.
   Les exécutions suivantes se font sans validation. **check** ne lit que les données du canal ;
   **preview** n’accède pas à Buffer.

Tableau par défaut : **Jardinage de balcon**. Définir PINTEREST_BOARD_NAME uniquement si le nom
diffère. Le canal doit correspondre au nom ou à l’identifiant public EcoBalcon ; s’il n’est pas
reconnu ou si plusieurs comptes correspondent, renseigner PINTEREST_CHANNEL_ID après vérification.

## Contrôle
- En cas de lien, média ou tableau manquant dans la réponse de Buffer, le brouillon n’est pas
  programmé. Si une programmation ne confirme pas ces champs, le script tente un retour en brouillon.
- Les créneaux déjà occupés dans Buffer sont ignorés. Ne pas relancer à l’aveugle après une erreur
  réseau : vérifier la file, puis relancer si nécessaire. Les anciens pins créés hors de Buffer
  peuvent ne pas figurer dans l’historique de l’API.
- Pour mettre en pause : passer PINTEREST_ENABLED à false. Annuler séparément dans Buffer les
  épingles déjà programmées si elles ne doivent pas partir.
- Renouveler la clé avant expiration. Sur un dépôt public, GitHub peut désactiver le cron
  après 60 jours sans activité ; l’onglet Actions permet de le réactiver.
- Aucun fichier du site n’est régénéré par le workflow. L’historique éditorial est lu dans Buffer.

Test local :
```sh
python -m pip install Pillow==12.2.0
python -m unittest discover -s scripts/pinterest
python scripts/pinterest/pins.py --mode preview
```
