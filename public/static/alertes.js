/* Alertes de l'espace de gestion : toutes les 30 secondes, on demande au serveur
   s'il y a de nouvelles commandes ou réservations depuis la dernière fois.
   Si oui : un son, un bandeau en bas à droite, un compteur dans l'onglet du navigateur
   et, si elles sont autorisées, une notification du système. */
(function () {
    "use strict";

    var script = document.currentScript;
    var URL_NOUVEAUTES = script.dataset.url;
    var PAGE = script.dataset.page;
    var INTERVALLE = 30000;                      // 30 secondes
    var CLE_COMMANDE = "fatou-vu-commande";      // dernier numéro de commande déjà vu
    var CLE_RESERVATION = "fatou-vu-reservation";
    var CLE_SON = "fatou-dernier-son";           // pour ne sonner qu'une fois par nouveauté

    var alerte = document.querySelector("[data-alerte]");
    var texte = document.querySelector("[data-alerte-texte]");
    var lienCommandes = document.querySelector("[data-alerte-commandes]");
    var lienReservations = document.querySelector("[data-alerte-reservations]");
    var boutonOk = document.querySelector("[data-alerte-ok]");
    var boutonNotifications = document.querySelector("[data-activer-notifications]");
    var titreOriginal = document.title;
    var dernierEtat = null;

    function lire(cle) {
        var valeur = localStorage.getItem(cle);
        return valeur === null ? null : parseInt(valeur, 10);
    }

    function pluriel(nombre, mot) {
        return nombre + " " + (nombre > 1 ? mot.replace(/(\S+)/g, "$1s") : mot);
    }

    // Petit « ding-dong » fabriqué par le navigateur (aucun fichier son à charger)
    function sonner() {
        try {
            var contexte = new (window.AudioContext || window.webkitAudioContext)();
            [[880, 0], [660, 0.22]].forEach(function (note) {
                var oscillateur = contexte.createOscillator();
                var volume = contexte.createGain();
                oscillateur.frequency.value = note[0];
                volume.gain.setValueAtTime(0.0001, contexte.currentTime + note[1]);
                volume.gain.exponentialRampToValueAtTime(0.3, contexte.currentTime + note[1] + 0.02);
                volume.gain.exponentialRampToValueAtTime(0.0001, contexte.currentTime + note[1] + 0.5);
                oscillateur.connect(volume).connect(contexte.destination);
                oscillateur.start(contexte.currentTime + note[1]);
                oscillateur.stop(contexte.currentTime + note[1] + 0.55);
            });
        } catch (erreur) { /* son bloqué par le navigateur : le bandeau suffit */ }
    }

    function marquerVu(quoi) {
        if (!dernierEtat) return;
        if (quoi !== "reservation") localStorage.setItem(CLE_COMMANDE, dernierEtat.derniere_commande);
        if (quoi !== "commande") localStorage.setItem(CLE_RESERVATION, dernierEtat.derniere_reservation);
    }

    function afficher(etat) {
        var commandes = etat.nouvelles_commandes;
        var reservations = etat.nouvelles_reservations;
        var total = commandes + reservations;

        document.title = total ? "(" + total + ") " + titreOriginal : titreOriginal;
        if (!total) {
            alerte.hidden = true;
            return;
        }

        var morceaux = [];
        if (commandes) morceaux.push(pluriel(commandes, "nouvelle commande"));
        if (reservations) morceaux.push(pluriel(reservations, "nouvelle réservation"));
        texte.textContent = "🛎️ " + morceaux.join(" et ") + " !";
        lienCommandes.hidden = !commandes;
        lienReservations.hidden = !reservations;
        alerte.hidden = false;

        // On ne sonne que si quelque chose est arrivé depuis le dernier son
        var signature = etat.derniere_commande + "-" + etat.derniere_reservation;
        if (sessionStorage.getItem(CLE_SON) !== signature) {
            sessionStorage.setItem(CLE_SON, signature);
            sonner();
            if (document.hidden && "Notification" in window && Notification.permission === "granted") {
                new Notification("Chez Fatou", { body: morceaux.join(" et "), tag: "fatou-nouveaute" });
            }
        }
    }

    function verifier() {
        var vuCommande = lire(CLE_COMMANDE);
        var vuReservation = lire(CLE_RESERVATION);
        var parametres = [];
        if (vuCommande !== null) parametres.push("commande=" + vuCommande);
        if (vuReservation !== null) parametres.push("reservation=" + vuReservation);

        fetch(URL_NOUVEAUTES + "?" + parametres.join("&"), { credentials: "same-origin", cache: "no-store" })
            .then(function (reponse) {
                if (reponse.status === 401) { arreter(); return null; }   // déconnectée : on arrête
                return reponse.ok ? reponse.json() : null;
            })
            .then(function (etat) {
                if (!etat) return;
                dernierEtat = etat;
                // Toute première visite : ce qui existe déjà n'est pas « nouveau »
                if (vuCommande === null || vuReservation === null) { marquerVu("tout"); return; }
                // Sur la page Commandes (ou Réservations), on voit déjà les nouveautés
                if (PAGE === "liste_commandes" && etat.nouvelles_commandes) { marquerVu("commande"); etat.nouvelles_commandes = 0; }
                if (PAGE === "liste_reservations" && etat.nouvelles_reservations) { marquerVu("reservation"); etat.nouvelles_reservations = 0; }
                afficher(etat);
            })
            .catch(function () { /* pas de réseau : on réessaiera au prochain tour */ });
    }

    var minuteur = null;
    function arreter() { clearInterval(minuteur); }

    boutonOk.addEventListener("click", function () {
        marquerVu("tout");
        dernierEtat.nouvelles_commandes = dernierEtat.nouvelles_reservations = 0;
        afficher(dernierEtat);
    });
    lienCommandes.addEventListener("click", function () { marquerVu("commande"); });
    lienReservations.addEventListener("click", function () { marquerVu("reservation"); });

    // Notifications du système (quand l'onglet est en arrière-plan) : il faut les autoriser une fois
    if ("Notification" in window && Notification.permission === "default" && boutonNotifications) {
        boutonNotifications.hidden = false;
        boutonNotifications.addEventListener("click", function () {
            Notification.requestPermission().then(function () { boutonNotifications.hidden = true; });
        });
    }

    verifier();
    minuteur = setInterval(verifier, INTERVALLE);
})();
