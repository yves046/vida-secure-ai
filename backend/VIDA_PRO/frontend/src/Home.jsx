import { Link } from "react-router-dom";

const features = [
  {
    number: "01",
    title: "Détection intelligente",
    description:
      "L'intelligence artificielle analyse les flux vidéo pour détecter les personnes et les situations suspectes.",
  },
  {
    number: "02",
    title: "Alertes en temps réel",
    description:
      "Recevez des notifications lorsqu'un événement important est détecté sur vos installations.",
  },
  {
    number: "03",
    title: "Preuves sécurisées",
    description:
      "Retrouvez les images, vidéos et rapports associés à chaque incident.",
  },
  {
    number: "04",
    title: "Surveillance centralisée",
    description:
      "Gérez vos caméras et consultez les événements depuis un espace client unique.",
  },
];

export default function Home() {
  return (
    <div className="min-h-screen bg-[#070B16] text-white">
      <header className="border-b border-white/10">
        <nav className="mx-auto flex max-w-7xl items-center justify-between px-6 py-5">
          <Link to="/" className="text-2xl font-black tracking-widest">
            VIDA<span className="text-blue-500">.</span>
          </Link>

          <div className="hidden items-center gap-8 text-sm text-gray-300 md:flex">
            <a href="#fonctionnalites" className="hover:text-white">
              Fonctionnalités
            </a>
            <a href="#fonctionnement" className="hover:text-white">
              Fonctionnement
            </a>
            <a href="#tarifs" className="hover:text-white">
              Tarifs
            </a>
          </div>

          <Link
            to="/login"
            className="rounded-lg border border-white/20 px-5 py-2.5 text-sm font-semibold transition hover:border-blue-400 hover:bg-blue-500/10"
          >
            Espace client
          </Link>
        </nav>
      </header>

      <main>
        <section className="relative overflow-hidden">
          <div className="absolute -right-40 -top-40 h-96 w-96 rounded-full bg-blue-600/20 blur-3xl" />
          <div className="absolute -bottom-40 -left-40 h-96 w-96 rounded-full bg-cyan-600/10 blur-3xl" />

          <div className="relative mx-auto grid max-w-7xl items-center gap-16 px-6 py-24 md:grid-cols-2 md:py-32">
            <div>
              <div className="mb-7 inline-flex items-center gap-2 rounded-full border border-blue-400/30 bg-blue-500/10 px-4 py-2 text-xs font-semibold uppercase tracking-wider text-blue-300">
                Sécurité intelligente · Intelligence artificielle
              </div>

              <h1 className="text-4xl font-black leading-tight tracking-tight md:text-6xl">
                Vos caméras voient.
                <span className="block text-blue-400">
                  VIDA comprend.
                </span>
              </h1>

              <p className="mt-7 max-w-xl text-lg leading-8 text-gray-400">
                Transformez vos vidéos de surveillance en informations utiles
                et exploitables. VIDA Secure AI analyse vos flux vidéo,
                détecte les événements importants et vous transmet les preuves.
              </p>

              <div className="mt-10 flex flex-wrap gap-4">
                <a
                  href="#fonctionnalites"
                  className="rounded-lg bg-blue-600 px-7 py-4 font-bold transition hover:bg-blue-500"
                >
                  Découvrir VIDA
                </a>

                <Link
                  to="/login"
                  className="rounded-lg border border-white/20 px-7 py-4 font-bold transition hover:bg-white/10"
                >
                  Accéder à mon espace
                </Link>
              </div>

              <p className="mt-8 text-sm text-gray-500">
                Une solution conçue pour exploiter vos caméras de surveillance
                existantes.
              </p>
            </div>

            <div className="rounded-2xl border border-white/10 bg-gradient-to-br from-[#14213D] to-[#0B1223] p-5 shadow-2xl shadow-blue-950/40">
              <div className="flex items-center justify-between border-b border-white/10 pb-5">
                <div>
                  <p className="font-bold">VIDA Secure AI</p>
                  <p className="mt-1 text-xs text-gray-400">
                    Centre de surveillance
                  </p>
                </div>
                <span className="rounded-full bg-green-500/10 px-3 py-1 text-xs text-green-400">
                  Système opérationnel
                </span>
              </div>

              <div className="mt-6 grid grid-cols-2 gap-4">
                <div className="rounded-xl border border-white/10 bg-white/5 p-5">
                  <p className="text-sm text-gray-400">Caméras</p>
                  <p className="mt-3 text-3xl font-bold">24/7</p>
                  <p className="mt-2 text-xs text-gray-500">
                    Surveillance continue
                  </p>
                </div>

                <div className="rounded-xl border border-white/10 bg-white/5 p-5">
                  <p className="text-sm text-gray-400">Analyse IA</p>
                  <p className="mt-3 text-3xl font-bold text-blue-400">
                    ACTIVE
                  </p>
                  <p className="mt-2 text-xs text-gray-500">
                    Analyse des événements
                  </p>
                </div>
              </div>

              <div className="mt-4 rounded-xl border border-blue-400/20 bg-blue-500/5 p-5">
                <div className="flex items-center justify-between">
                  <p className="font-semibold">Analyse intelligente</p>
                  <span className="text-xs text-blue-300">VIDA AI</span>
                </div>

                <div className="mt-5 space-y-4">
                  <div className="flex items-center gap-3">
                    <div className="h-2 w-2 rounded-full bg-green-400" />
                    <p className="text-sm text-gray-300">
                      Analyse des flux vidéo
                    </p>
                  </div>
                  <div className="flex items-center gap-3">
                    <div className="h-2 w-2 rounded-full bg-blue-400" />
                    <p className="text-sm text-gray-300">
                      Détection des personnes
                    </p>
                  </div>
                  <div className="flex items-center gap-3">
                    <div className="h-2 w-2 rounded-full bg-yellow-400" />
                    <p className="text-sm text-gray-300">
                      Génération de preuves et rapports
                    </p>
                  </div>
                </div>
              </div>

              <p className="mt-5 text-center text-xs text-gray-500">
                Illustration de l'interface VIDA Secure AI
              </p>
            </div>
          </div>
        </section>

        <section
          id="fonctionnalites"
          className="border-t border-white/10 bg-[#0B1120] px-6 py-24"
        >
          <div className="mx-auto max-w-7xl">
            <div className="max-w-2xl">
              <p className="text-sm font-bold uppercase tracking-widest text-blue-400">
                Nos fonctionnalités
              </p>
              <h2 className="mt-4 text-3xl font-bold md:text-5xl">
                La vidéosurveillance devient intelligente.
              </h2>
              <p className="mt-5 leading-7 text-gray-400">
                VIDA ajoute une couche d'intelligence à votre infrastructure
                de vidéosurveillance pour faciliter la détection et le suivi
                des incidents.
              </p>
            </div>

            <div className="mt-14 grid gap-5 sm:grid-cols-2 lg:grid-cols-4">
              {features.map((feature) => (
                <article
                  key={feature.number}
                  className="rounded-2xl border border-white/10 bg-white/[0.03] p-7 transition hover:-translate-y-1 hover:border-blue-400/40"
                >
                  <p className="text-sm font-bold text-blue-400">
                    {feature.number}
                  </p>
                  <h3 className="mt-7 text-xl font-bold">
                    {feature.title}
                  </h3>
                  <p className="mt-4 text-sm leading-7 text-gray-400">
                    {feature.description}
                  </p>
                </article>
              ))}
            </div>
          </div>
        </section>

        <section id="fonctionnement" className="px-6 py-24">
          <div className="mx-auto max-w-7xl">
            <div className="text-center">
              <p className="text-sm font-bold uppercase tracking-widest text-blue-400">
                Notre fonctionnement
              </p>
              <h2 className="mt-4 text-3xl font-bold md:text-5xl">
                De la caméra à l'information.
              </h2>
            </div>

            <div className="mt-14 grid gap-8 md:grid-cols-3">
              {[
                ["01", "Connectez", "Vos caméras compatibles sont reliées à la plateforme VIDA."],
                ["02", "Analysez", "L'intelligence artificielle analyse les flux et identifie les événements."],
                ["03", "Agissez", "Consultez les alertes, les images et les rapports pour prendre les bonnes décisions."],
              ].map(([number, title, description]) => (
                <div key={number} className="text-center">
                  <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-blue-600/15 text-xl font-bold text-blue-400">
                    {number}
                  </div>
                  <h3 className="mt-6 text-xl font-bold">{title}</h3>
                  <p className="mx-auto mt-3 max-w-sm leading-7 text-gray-400">
                    {description}
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section
          id="tarifs"
          className="border-t border-white/10 bg-[#0B1120] px-6 py-24"
        >
          <div className="mx-auto max-w-4xl text-center">
            <p className="text-sm font-bold uppercase tracking-widest text-blue-400">
              Une offre simple
            </p>
            <h2 className="mt-4 text-3xl font-bold md:text-5xl">
              Une meilleure exploitation de vos caméras.
            </h2>
            <p className="mt-5 text-gray-400">
              Une tarification par caméra pour adapter la solution à votre
              installation.
            </p>

            <div className="mx-auto mt-12 max-w-md rounded-2xl border border-blue-400/30 bg-gradient-to-b from-blue-500/10 to-transparent p-9 text-left">
              <p className="font-semibold text-blue-300">VIDA PRO</p>
              <div className="mt-5 flex items-end gap-2">
                <span className="text-5xl font-black">10 000</span>
                <span className="pb-2 text-gray-400">FCFA / mois</span>
              </div>
              <p className="mt-2 text-sm text-gray-400">
                Par caméra activée
              </p>

              <div className="my-8 border-t border-white/10" />

              <ul className="space-y-4 text-sm text-gray-300">
                <li>Détection intelligente des personnes</li>
                <li>Alertes sur les événements détectés</li>
                <li>Accès aux preuves et rapports</li>
                <li>Gestion des caméras depuis votre espace client</li>
              </ul>

              <Link
                to="/login"
                className="mt-9 block rounded-lg bg-blue-600 px-6 py-4 text-center font-bold transition hover:bg-blue-500"
              >
                Accéder à VIDA
              </Link>
            </div>
          </div>
        </section>

        <section id="contact" className="px-6 py-20">
          <div className="mx-auto max-w-5xl rounded-3xl border border-blue-400/20 bg-blue-500/10 px-8 py-14 text-center">
            <h2 className="text-3xl font-bold md:text-4xl">
              Faites évoluer votre sécurité.
            </h2>
            <p className="mx-auto mt-5 max-w-2xl leading-7 text-gray-300">
              Découvrez comment VIDA Secure AI peut transformer votre
              vidéosurveillance en un véritable outil d'aide à la décision.
            </p>
            <Link
              to="/login"
              className="mt-8 inline-block rounded-lg bg-blue-600 px-8 py-4 font-bold hover:bg-blue-500"
            >
              Espace client VIDA
            </Link>
          </div>
        </section>
      </main>

      <footer className="border-t border-white/10 px-6 py-8">
        <div className="mx-auto flex max-w-7xl flex-col justify-between gap-4 text-sm text-gray-500 md:flex-row">
          <p>© {new Date().getFullYear()} VIDA Secure AI. Tous droits réservés.</p>
          <p>La vidéosurveillance augmentée par l'intelligence artificielle.</p>
        </div>
      </footer>
    </div>
  );
}
