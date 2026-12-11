/* Service worker de Chez Fatou : rend le site installable et rapide sur téléphone.
   - Pages : toujours la version fraîche du serveur ; sans réseau, la dernière version vue,
     ou la page « hors ligne ».
   - CSS, JS, icônes, polices : servis depuis le téléphone, mis à jour en arrière-plan.
   - Photos des plats : gardées sur le téléphone (elles ne changent jamais).
   - Espace de gestion, formulaires (POST), factures, suivi, livreurs : jamais mis en cache. */
const VERSION = "chez-fatou-v4";
const PAGE_HORS_LIGNE = "/hors-ligne";
const A_PRECHARGER = [PAGE_HORS_LIGNE, "/static/style.css", "/static/mobile.css", "/static/site.js",
                      "/static/images/logo.svg", "/static/icons/icon-192.png"];

self.addEventListener("install", (evenement) => {
    evenement.waitUntil(caches.open(VERSION).then((cache) => cache.addAll(A_PRECHARGER)).then(() => self.skipWaiting()));
});

self.addEventListener("activate", (evenement) => {
    evenement.waitUntil(
        caches.keys()
            .then((noms) => Promise.all(noms.filter((nom) => nom !== VERSION).map((nom) => caches.delete(nom))))
            .then(() => self.clients.claim())
    );
});

function aNePasGarder(url) {
    return url.pathname.startsWith("/admin") || url.pathname.startsWith("/facture")
        || url.pathname.startsWith("/commande/") || url.pathname.startsWith("/reservation/")
        || url.pathname.startsWith("/suivi/") || url.pathname.startsWith("/livreur/");
}

self.addEventListener("fetch", (evenement) => {
    const requete = evenement.request;
    if (requete.method !== "GET") return;
    const url = new URL(requete.url);

    // Polices Google : servies depuis le téléphone une fois téléchargées
    if (url.origin.includes("fonts.g")) {
        evenement.respondWith(depuisLeCacheSinonReseau(requete));
        return;
    }
    if (url.origin !== self.location.origin || aNePasGarder(url)) return;

    if (requete.mode === "navigate") {
        evenement.respondWith(
            fetch(requete)
                .then((reponse) => {
                    if (reponse.ok) { const copie = reponse.clone(); caches.open(VERSION).then((c) => c.put(requete, copie)); }
                    return reponse;
                })
                .catch(() => caches.match(requete).then((page) => page || caches.match(PAGE_HORS_LIGNE)))
        );
    } else if (url.pathname.startsWith("/photos/")) {
        evenement.respondWith(depuisLeCacheSinonReseau(requete));
    } else if (url.pathname.startsWith("/static/")) {
        // Réponse immédiate depuis le téléphone, mise à jour en arrière-plan pour la prochaine fois
        evenement.respondWith(
            caches.open(VERSION).then((cache) => cache.match(requete).then((enCache) => {
                const frais = fetch(requete).then((reponse) => { if (reponse.ok) cache.put(requete, reponse.clone()); return reponse; })
                                            .catch(() => enCache);
                return enCache || frais;
            }))
        );
    }
});

function depuisLeCacheSinonReseau(requete) {
    return caches.match(requete).then((enCache) => enCache || fetch(requete).then((reponse) => {
        if (reponse.ok || reponse.type === "opaque") {
            const copie = reponse.clone();
            caches.open(VERSION).then((cache) => cache.put(requete, copie));
        }
        return reponse;
    }));
}
