// =====================================================================
// Chez Fatou · petits comportements de la page (dans le navigateur)
// Le site fonctionne aussi SANS ce fichier : il ne fait qu'ajouter du confort.
// =====================================================================

(function () {
    "use strict";

    // ----- 1. L'en-tête se transforme quand on fait défiler la page -----
    const entete = document.querySelector(".entete");
    function surDefilement() {
        if (entete) entete.classList.toggle("defile", window.scrollY > 12);
    }
    surDefilement();
    window.addEventListener("scroll", surDefilement, { passive: true });

    // ----- 2. Le menu des téléphones (bouton ☰) -----
    const boutonMenu = document.querySelector(".bouton-menu");
    const navigation = document.querySelector(".nav-principale");
    if (boutonMenu && navigation) {
        boutonMenu.addEventListener("click", function () {
            const ouvert = navigation.classList.toggle("ouverte");
            entete.classList.toggle("menu-ouvert", ouvert);
            boutonMenu.setAttribute("aria-expanded", String(ouvert));
            boutonMenu.setAttribute("aria-label", ouvert ? "Fermer le menu" : "Ouvrir le menu");
        });
        // Un clic sur un lien referme le menu
        navigation.addEventListener("click", function (evenement) {
            if (evenement.target.closest("a")) {
                navigation.classList.remove("ouverte");
                entete.classList.remove("menu-ouvert");
                boutonMenu.setAttribute("aria-expanded", "false");
            }
        });
    }

    // ----- 3. Apparition en fondu des éléments quand ils entrent à l'écran -----
    const aFaireApparaitre = document.querySelectorAll(".apparition");
    if ("IntersectionObserver" in window) {
        const observateur = new IntersectionObserver(function (entrees) {
            entrees.forEach(function (entree) {
                if (entree.isIntersecting) {
                    entree.target.classList.add("visible");
                    observateur.unobserve(entree.target);   // une seule fois suffit
                }
            });
        }, { threshold: 0.12, rootMargin: "0px 0px -40px 0px" });
        aFaireApparaitre.forEach(function (element) { observateur.observe(element); });
    } else {
        aFaireApparaitre.forEach(function (element) { element.classList.add("visible"); });
    }

    // ----- 4. Recherche instantanée dans le menu -----
    // On compare sans accents ni majuscules : « mafe » trouve « Mafé »
    function normaliser(texte) {
        return texte.replace(/[œŒ]/g, "oe").replace(/[æÆ]/g, "ae")   // ligatures
                    .normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
    }
    const champRecherche = document.querySelector("[data-recherche-instantanee]");
    if (champRecherche) {
        const cartes = Array.from(document.querySelectorAll("[data-plat]"));
        const messageVide = document.querySelector("[data-aucun-resultat]");
        champRecherche.addEventListener("input", function () {
            const recherche = normaliser(champRecherche.value.trim());
            let visibles = 0;
            cartes.forEach(function (carte) {
                const correspond = normaliser(carte.dataset.plat).includes(recherche);
                carte.hidden = !correspond;
                if (correspond) {
                    visibles += 1;
                    carte.classList.add("visible");
                }
            });
            if (messageVide) messageVide.hidden = visibles !== 0;
        });
    }

    // ----- 5. Page Commander : boutons + / −, total en direct, adresse -----
    const formulaireCommande = document.querySelector("[data-commande]");
    if (formulaireCommande) {
        const lignes = Array.from(formulaireCommande.querySelectorAll("[data-ligne]"));
        const resume = formulaireCommande.querySelector("[data-resume]");
        const totaux = formulaireCommande.querySelectorAll("[data-total]");          // récapitulatif + barre du bas (téléphone)
        const nombrePlats = formulaireCommande.querySelector("[data-nombre-plats]");

        function enFcfa(nombre) {
            return nombre.toLocaleString("fr-FR") + " FCFA";
        }

        function lireQuantite(champ) {
            const valeur = parseInt(champ.value, 10);
            return Number.isNaN(valeur) ? 0 : Math.min(Math.max(valeur, 0), 20);
        }

        // Recalcule le récapitulatif (affichage seulement : le serveur recalcule tout à l'envoi)
        function mettreAJour() {
            let somme = 0;
            let nombre = 0;
            resume.innerHTML = "";
            lignes.forEach(function (ligne) {
                const quantite = lireQuantite(ligne.querySelector("[data-quantite]"));
                const prix = parseInt(ligne.dataset.prix, 10);
                ligne.classList.toggle("choisie", quantite > 0);
                if (quantite > 0) {
                    somme += quantite * prix;
                    nombre += quantite;
                    const element = document.createElement("li");
                    const nom = document.createElement("span");
                    const montant = document.createElement("span");
                    nom.textContent = quantite + " × " + ligne.dataset.nom;   // textContent : jamais de HTML injecté
                    montant.textContent = enFcfa(quantite * prix);
                    element.append(nom, montant);
                    resume.append(element);
                }
            });
            if (somme === 0) {
                const vide = document.createElement("li");
                vide.className = "recap-vide";
                vide.textContent = "Aucun plat pour l'instant.";
                resume.append(vide);
            }
            totaux.forEach(function (total) { total.textContent = enFcfa(somme); });
            if (nombrePlats) {
                nombrePlats.textContent = nombre === 0 ? "Aucun plat" : nombre + (nombre > 1 ? " plats" : " plat");
            }
        }

        lignes.forEach(function (ligne) {
            const champ = ligne.querySelector("[data-quantite]");
            ligne.querySelector("[data-plus]").addEventListener("click", function () {
                champ.value = Math.min(lireQuantite(champ) + 1, 20);
                mettreAJour();
            });
            ligne.querySelector("[data-moins]").addEventListener("click", function () {
                champ.value = Math.max(lireQuantite(champ) - 1, 0);
                mettreAJour();
            });
            champ.addEventListener("input", mettreAJour);
        });

        // L'adresse ne sert que pour la livraison : on la replie sinon
        const blocAdresse = formulaireCommande.querySelector("[data-adresse]");
        const choixMode = formulaireCommande.querySelectorAll('input[name="mode"]');
        function afficherAdresse() {
            const livraison = formulaireCommande.querySelector('input[name="mode"]:checked');
            const estLivraison = livraison && livraison.value === "livraison";
            blocAdresse.classList.toggle("replie", !estLivraison);
            // Seule l'adresse est obligatoire : la zone se déduit de l'adresse
            blocAdresse.querySelectorAll("input").forEach(function (champ) {
                champ.required = Boolean(estLivraison);
            });
            // En livraison, le paiement se règle avec le livreur : on cache le choix du mode
            const choixPaiementBloc = formulaireCommande.querySelector("[data-paiement-choix]");
            const messageLivraison = formulaireCommande.querySelector("[data-paiement-livraison]");
            if (choixPaiementBloc && messageLivraison) {
                choixPaiementBloc.hidden = Boolean(estLivraison);
                messageLivraison.hidden = !estLivraison;
            }
        }
        choixMode.forEach(function (choix) { choix.addEventListener("change", afficherAdresse); });

        // La zone se déduit de l'adresse saisie (mêmes règles que detecter_zone() en Python)
        const champAdresse = formulaireCommande.querySelector("[data-adresse-saisie]");
        const choixZone = formulaireCommande.querySelector("[data-zone-commande]");
        const messageZone = formulaireCommande.querySelector("[data-zone-detectee]");
        const donneesZones = document.getElementById("mots-des-zones");
        if (champAdresse && choixZone && donneesZones) {
            const reglages = JSON.parse(donneesZones.textContent);
            // Tous les mots, du plus long au plus court : « grand yoff » doit passer avant « yoff »
            const mots = [];
            Object.keys(reglages.zones).forEach(function (zone) {
                reglages.zones[zone].forEach(function (mot) { mots.push({ mot: mot, zone: zone }); });
            });
            mots.sort(function (a, b) { return b.mot.length - a.mot.length; });

            function simplifier(texte) {
                return normaliser(texte).replace(/[^a-z0-9]+/g, " ").trim().replace(/\s+/g, " ");
            }
            function detecterZone(adresse) {
                const texte = " " + simplifier(adresse) + " ";
                const trouve = mots.find(function (entree) { return texte.includes(" " + entree.mot + " "); });
                return trouve ? trouve.zone : reglages.autre;
            }

            let choixManuel = false;   // devient vrai si le client choisit lui-même dans la liste
            let zoneParGps = false;    // devient vrai si la zone vient de la position partagée (plus fiable que l'adresse)
            choixZone.addEventListener("change", function () {
                choixManuel = choixZone.value !== "";
                messageZone.textContent = choixManuel ? "Zone choisie par vous : " + choixZone.value : "";
                messageZone.className = "zone-detectee";
            });

            function majZone() {
                if (choixManuel || zoneParGps) return;
                const adresse = champAdresse.value.trim();
                if (adresse === "") {
                    choixZone.value = "";
                    messageZone.textContent = "";
                    return;
                }
                const zone = detecterZone(adresse);
                choixZone.value = zone;
                if (zone === reglages.autre) {
                    messageZone.textContent = "Quartier non reconnu : « " + reglages.autre + " ». Vous pouvez aussi le choisir dans la liste.";
                    messageZone.className = "zone-detectee zone-inconnue";
                } else {
                    messageZone.textContent = "✓ Zone détectée : " + zone;
                    messageZone.className = "zone-detectee zone-trouvee";
                }
            }
            champAdresse.addEventListener("input", majZone);
            if (choixZone.value === "") majZone();   // formulaire réaffiché après une erreur

            // ----- Partager ma position : GPS du téléphone, avec l'accord du client -----
            const blocPosition = formulaireCommande.querySelector("[data-localisation]");
            const centres = JSON.parse((document.getElementById("centres-zones") || {}).textContent || "{}");
            if (blocPosition) {
                const bouton = blocPosition.querySelector("[data-localiser]");
                const texteBouton = blocPosition.querySelector("[data-localiser-texte]");
                const etat = blocPosition.querySelector("[data-localisation-etat]");
                const champLat = blocPosition.querySelector("[data-latitude]");
                const champLng = blocPosition.querySelector("[data-longitude]");

                function distanceKm(a, b) {
                    const rad = Math.PI / 180;
                    const h = Math.sin((b[0] - a[0]) * rad / 2) ** 2
                            + Math.cos(a[0] * rad) * Math.cos(b[0] * rad) * Math.sin((b[1] - a[1]) * rad / 2) ** 2;
                    return 2 * 6371 * Math.asin(Math.sqrt(h));
                }
                function zoneProche(lat, lng) {
                    let meilleure = null, plusCourte = Infinity;
                    Object.keys(centres).forEach(function (zone) {
                        const d = distanceKm([lat, lng], centres[zone]);
                        if (d < plusCourte) { plusCourte = d; meilleure = zone; }
                    });
                    return plusCourte <= 4 ? meilleure : reglages.autre;
                }
                function afficherEtat(classe, texte, lat, lng) {
                    blocPosition.className = "localisation champ-pleine-largeur " + classe;
                    etat.textContent = texte;
                    if (lat !== undefined) {
                        const lien = document.createElement("a");
                        lien.href = "https://www.google.com/maps?q=" + lat + "," + lng;
                        lien.target = "_blank"; lien.rel = "noopener";
                        lien.textContent = "Vérifier sur la carte";
                        etat.append(" · ", lien);
                    }
                }
                function positionTrouvee(position) {
                    const lat = Number(position.coords.latitude.toFixed(6));
                    const lng = Number(position.coords.longitude.toFixed(6));
                    champLat.value = lat; champLng.value = lng;
                    texteBouton.textContent = "Position partagée ✓";
                    bouton.disabled = false;
                    const precision = Math.round(position.coords.accuracy);
                    afficherEtat("ok", "📍 Position enregistrée (précision ± " + precision + " m).", lat, lng);
                    if (!choixManuel) {
                        const zone = zoneProche(lat, lng);
                        if (zone !== reglages.autre) {
                            zoneParGps = true;
                            choixZone.value = zone;
                            messageZone.textContent = "✓ Zone d'après votre position : " + zone;
                            messageZone.className = "zone-detectee zone-trouvee";
                        }
                    }
                }
                function positionRefusee(erreur) {
                    bouton.disabled = false;
                    texteBouton.textContent = "Réessayer";
                    afficherEtat("erreur", erreur.code === 1
                        ? "Position refusée. Ce n'est pas grave : indiquez un point de repère, le livreur vous appellera au besoin."
                        : "Position introuvable pour le moment. Indiquez un point de repère, ou réessayez dehors.");
                }
                if (!("geolocation" in navigator)) {
                    bouton.hidden = true;
                } else {
                    bouton.addEventListener("click", function () {
                        bouton.disabled = true;
                        texteBouton.textContent = "Recherche de votre position…";
                        navigator.geolocation.getCurrentPosition(positionTrouvee, positionRefusee,
                            { enableHighAccuracy: true, timeout: 15000, maximumAge: 60000 });
                    });
                }
                // Formulaire réaffiché après une erreur : la position déjà partagée est conservée
                if (champLat.value && champLng.value) {
                    texteBouton.textContent = "Position partagée ✓";
                    afficherEtat("ok", "📍 Position enregistrée.", champLat.value, champLng.value);
                }
            }
        }

        // Le paiement : on n'affiche que l'explication du mode choisi
        const choixPaiement = formulaireCommande.querySelectorAll("[data-choix-paiement]");
        const infosPaiement = formulaireCommande.querySelectorAll("[data-info-paiement]");
        function afficherInfoPaiement() {
            const coche = formulaireCommande.querySelector("[data-choix-paiement]:checked");
            infosPaiement.forEach(function (info) {
                info.hidden = !coche || info.dataset.infoPaiement !== coche.value;
            });
        }
        choixPaiement.forEach(function (choix) { choix.addEventListener("change", afficherInfoPaiement); });
        afficherInfoPaiement();

        // Premier affichage : on replie l'adresse SANS animation, puis on réactive l'animation
        blocAdresse.style.transition = "none";
        afficherAdresse();
        requestAnimationFrame(function () {
            requestAnimationFrame(function () { blocAdresse.style.transition = ""; });
        });
        mettreAJour();
    }

    // ----- 6. Page Avis : la note de livraison n'apparaît que si on a été livré -----
    const zoneAvis = document.querySelector("[data-zone-avis]");
    const blocNoteLivraison = document.querySelector("[data-note-livraison]");
    if (zoneAvis && blocNoteLivraison) {
        function afficherNoteLivraison() {
            blocNoteLivraison.hidden = zoneAvis.value === "";
        }
        zoneAvis.addEventListener("change", afficherNoteLivraison);
        afficherNoteLivraison();
    }

    // ----- 7. Gestion : la carte des livraisons (bibliothèque Leaflet) -----
    const zoneCarte = document.getElementById("carte-livraisons");
    const donneesCarte = document.getElementById("donnees-carte");
    if (zoneCarte && donneesCarte && window.L) {
        const donnees = JSON.parse(donneesCarte.textContent);
        const carte = L.map(zoneCarte, { scrollWheelZoom: false });
        L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
            maxZoom: 18,
            attribution: "© contributeurs OpenStreetMap",
        }).addTo(carte);

        // Une bulle d'information construite avec textContent : jamais de HTML injecté
        function bulle(titre, details) {
            const bloc = document.createElement("div");
            const gras = document.createElement("strong");
            gras.textContent = titre;
            bloc.append(gras);
            details.forEach(function (ligne) {
                bloc.append(document.createElement("br"), document.createTextNode(ligne));
            });
            return bloc;
        }

        const couleurs = { libre: "#2e7d4f", course: "#e08e2b", pause: "#8a8f9c" };
        const libelles = { libre: "Libre", course: "En course", pause: "En pause" };
        const points = [];

        const resto = donnees.restaurant;
        L.circleMarker([resto.lat, resto.lng], { radius: 12, color: "#14213d", weight: 3, fillColor: "#c8963e", fillOpacity: 1 })
            .bindPopup(bulle("Chez Fatou", ["Le restaurant"])).addTo(carte);
        points.push([resto.lat, resto.lng]);

        donnees.livreurs.forEach(function (livreur) {
            L.circleMarker([livreur.lat, livreur.lng], {
                radius: 9, color: "#ffffff", weight: 2, fillColor: couleurs[livreur.etat], fillOpacity: 1,
            }).bindPopup(bulle(livreur.nom, [livreur.vehicule + " · " + libelles[livreur.etat], "Position : " + livreur.position]))
              .bindTooltip(livreur.nom).addTo(carte);
            points.push([livreur.lat, livreur.lng]);
        });

        donnees.clients.forEach(function (client) {
            L.circleMarker([client.lat, client.lng], {
                radius: client.precise ? 8 : 7, color: client.precise ? "#14213d" : "#ffffff", weight: 2, fillColor: "#b8412a", fillOpacity: 1,
            }).bindPopup(bulle("Commande n°" + client.numero, [client.client + " · " + (client.zone || "zone ?"),
                                                              client.precise ? "📍 Position GPS du client" : "Position approximative (centre de la zone)",
                                                              client.repere ? "Repère : " + client.repere : "",
                                                              "Livreur : " + (client.livreur || "à assigner")].filter(Boolean)))
              .addTo(carte);
            points.push([client.lat, client.lng]);
        });

        carte.fitBounds(points, { padding: [30, 30] });
    }

    // ----- 8. Gestion : aperçu immédiat de la photo choisie pour un plat -----
    const choixPhoto = document.querySelector("[data-choix-photo]");
    const apercu = document.querySelector("[data-apercu]");
    if (choixPhoto && apercu) {
        choixPhoto.addEventListener("change", function () {
            const fichier = choixPhoto.files[0];
            if (!fichier) return;
            const image = document.createElement("img");
            image.className = "apercu-image";
            image.alt = "Aperçu de la photo choisie";
            image.src = URL.createObjectURL(fichier);   // adresse temporaire, uniquement dans ce navigateur
            apercu.replaceChildren(image);
        });
    }
    // ----- 9. Application installable (téléphone) -----
    // Le service worker rend le site installable, plus rapide, et affiche une page « hors ligne » sans réseau
    if ("serviceWorker" in navigator && window.isSecureContext) {
        window.addEventListener("load", function () { navigator.serviceWorker.register("/sw.js").catch(function () {}); });
    }

    const installer = document.querySelector("[data-installer]");
    const dejaInstallee = window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
    if (dejaInstallee) document.documentElement.classList.add("app-installee");

    if (installer && !dejaInstallee && localStorage.getItem("fatou-installer-ferme") === null
        && window.matchMedia("(max-width: 860px)").matches
        && (location.pathname === "/" || location.pathname === "/menu")) {   // jamais au milieu d'une commande
        const boutonInstaller = installer.querySelector("[data-installer-bouton]");
        const estIphone = /iphone|ipad|ipod/i.test(navigator.userAgent) && !window.MSStream;
        let invitation = null;

        function montrer() { setTimeout(function () { installer.hidden = false; }, 2500); }
        function fermer() { installer.hidden = true; localStorage.setItem("fatou-installer-ferme", "1"); }

        installer.querySelector("[data-installer-fermer]").addEventListener("click", fermer);

        if (estIphone) {
            // iPhone : pas de bouton d'installation possible, on explique le geste (Partager → Sur l'écran d'accueil)
            installer.querySelector("[data-installer-android]").hidden = true;
            installer.querySelector("[data-installer-ios]").hidden = false;
            boutonInstaller.hidden = true;
            montrer();
        } else {
            // Android (Chrome, Samsung Internet...) : le navigateur fournit la vraie fenêtre d'installation
            window.addEventListener("beforeinstallprompt", function (evenement) {
                evenement.preventDefault();
                invitation = evenement;
                montrer();
            });
            boutonInstaller.addEventListener("click", function () {
                if (!invitation) return;
                invitation.prompt();
                invitation.userChoice.finally(function () { invitation = null; fermer(); });
            });
        }
        window.addEventListener("appinstalled", fermer);
    }
})();
