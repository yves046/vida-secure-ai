
import { useEffect, useState } from "react";
import CameraManager from "./components/CameraManager";
import API from "./api";

function Dashboard() {
  const [activeSection, setActiveSection] = useState("dashboard");
  const [email, setEmail] = useState("Chargement...");
  const [stats, setStats] = useState({ cameras: 0, online_cameras: 0, offline_cameras: 0, alerts: 0 });
  const [alerts, setAlerts] = useState([]);
  const [evidenceUrls, setEvidenceUrls] = useState({});

  const navigation = [
    { id: "dashboard", label: "Dashboard", icon: "▦" },
    { id: "cameras", label: "Caméras", icon: "◉" },
    { id: "alerts", label: "Alertes", icon: "⚠" },
    { id: "reports", label: "Rapports", icon: "▤" },
    { id: "billing", label: "Facturation", icon: "€" },
  ];

  const sectionTitles = {
    dashboard: "Vue d'ensemble",
    cameras: "Gestion des caméras",
    alerts: "Centre des alertes",
    reports: "Centre des rapports",
    billing: "Facturation",
  };

  const fetchUser = async () => {
    try {
      const token = localStorage.getItem("token");

      if (!token) {
        setEmail("Non connecté");
        return;
      }

      const res = await API.get("/dashboard", {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });

      setEmail(res.data.email);
    } catch (err) {
      console.error("Erreur utilisateur :", err);
      setEmail("Erreur serveur");
    }
  };

  const fetchStats = async () => {
    try {
      const token = localStorage.getItem("token");

      const res = await API.get("/stats", {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });

      setStats(res.data);
    } catch (err) {
      console.error("Erreur statistiques :", err);
    }
  };

  const fetchAlerts = async () => {
    try {
      const token = localStorage.getItem("token");

      const res = await API.get("/alerts", {
        headers: {
          Authorization: `Bearer ${token}`,
        },
      });

      setAlerts(res.data);
      await fetchSecureEvidence(res.data);
    } catch (err) {
      console.error("Erreur alertes :", err);
    }
  };

  const fetchSecureEvidence = async (alertsData) => {
    const token = localStorage.getItem("token");

    if (!token) return;

    const urls = {};

    for (const alert of alertsData) {
      urls[alert.id] = {};

      for (const type of ["image", "video", "pdf"]) {
        const securePath = alert[type];

        if (!securePath) continue;

        try {
          const response = await API.get(securePath, {
            headers: {
              Authorization: `Bearer ${token}`,
            },
            responseType: "blob",
          });

          urls[alert.id][type] = URL.createObjectURL(
            response.data
          );
        } catch (err) {
          console.error(
            `Erreur chargement ${type} pour ${alert.id}`,
            err
          );
        }
      }
    }

    setEvidenceUrls((previousUrls) => {
      Object.values(previousUrls).forEach((evidence) => {
        Object.values(evidence).forEach((url) => {
          URL.revokeObjectURL(url);
        });
      });

      return urls;
    });
  };

  useEffect(() => {
    fetchUser();
    fetchStats();
    fetchAlerts();

    // Actualisation automatique des statistiques toutes les 10 secondes
    const statsInterval = setInterval(() => {
      fetchStats();
    }, 10000);

    return () => {
      clearInterval(statsInterval);

      setEvidenceUrls((previousUrls) => {
        Object.values(previousUrls).forEach((evidence) => {
          Object.values(evidence).forEach((url) => {
            URL.revokeObjectURL(url);
          });
        });
        return {};
      });
    };
  }, []);
  const logout = () => {
    localStorage.removeItem("token");
    window.location.href = "/login";
  };

  const triggerAlert = async () => {
    try {
      const token = localStorage.getItem("token");

      await API.post(
        "/test-alert",
        {},
        {
          headers: {
            Authorization: `Bearer ${token}`,
          },
        }
      );

      alert("Alerte envoyée.");

      await Promise.all([
        fetchAlerts(),
        fetchStats(),
      ]);
    } catch (err) {
      console.error("Erreur alerte :", err);
      alert(
        err.response?.data?.detail ||
        "Impossible de déclencher l'alerte."
      );
    }
  };

  const getSeverityColor = (type) => {
    if (type === "CRITIQUE") return "text-red-500";
    if (type === "ÉLEVÉ") return "text-orange-400";
    if (type === "MODÉRÉ") return "text-yellow-400";
    return "text-green-400";
  };

  const renderAlert = (a) => (
    <div
      key={a.id}
      className="bg-gray-800 p-5 rounded-xl border border-gray-700"
    >
      <div className="flex justify-between items-center">
        <p className={`font-bold text-lg ${getSeverityColor(a.type)}`}>
          {a.type}
        </p>

        <span className="text-xs bg-red-500/20 text-red-300 px-2 py-1 rounded">
          ALERTE
        </span>
      </div>

      <p className="text-white mt-3">
        Zone : <span className="font-semibold">{a.zone}</span>
      </p>

      <p className="text-gray-300 mt-1">
        Personnes détectées : {a.persons}
      </p>

      <p className="text-gray-500 text-sm mt-3">
        {a.timestamp}
      </p>

      {evidenceUrls[a.id]?.image && (
        <img
          src={evidenceUrls[a.id].image}
          alt="Preuve de l'incident"
          className="w-full max-h-96 object-contain rounded-lg mt-3 bg-gray-950"
        />
      )}

      {evidenceUrls[a.id]?.video && (
        <video
          controls
          src={evidenceUrls[a.id].video}
          className="w-full rounded-lg border border-gray-700 mt-4"
        >
          Votre navigateur ne supporte pas la vidéo.
        </video>
      )}

      {evidenceUrls[a.id]?.pdf && (
        <a
          href={evidenceUrls[a.id].pdf}
          target="_blank"
          rel="noreferrer"
          className="inline-block mt-3 text-cyan-400 hover:text-cyan-300"
        >
          Télécharger le rapport PDF
        </a>
      )}
    </div>
  );

  const renderDashboard = () => (
  <div className="space-y-8">

    {/* STATISTIQUES */}
    <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-5">

      <div className="bg-gray-800 p-6 rounded-xl border border-gray-700">
        <p className="text-gray-400">Caméras enregistrées</p>
        <h2 className="text-3xl font-bold mt-2">
          {stats.cameras}
        </h2>
      </div>

      <div className="bg-gray-800 p-6 rounded-xl border border-gray-700">
        <p className="text-gray-400">Caméras en ligne</p>
        <h2 className="text-3xl font-bold mt-2 text-green-400">
          {stats.online_cameras}
        </h2>
      </div>

      <div className="bg-gray-800 p-6 rounded-xl border border-gray-700">
        <p className="text-gray-400">Caméras hors ligne</p>
        <h2 className="text-3xl font-bold mt-2 text-red-400">
          {stats.offline_cameras}
        </h2>
      </div>

      <div className="bg-gray-800 p-6 rounded-xl border border-gray-700">
        <p className="text-gray-400">Alertes enregistrées</p>
        <h2 className="text-3xl font-bold mt-2">
          {stats.alerts}
        </h2>
      </div>

    </div>

    {/* COMPTE CLIENT */}
    <div className="bg-gray-800 p-6 rounded-xl border border-gray-700">
      <p className="text-gray-400">Compte client</p>
      <h2 className="text-xl font-bold mt-2">Connecté</h2>
      <p className="text-green-400 text-sm mt-1">{email}</p>
    </div>

    {/* ACTIONS RAPIDES */}
    <div>
      <h2 className="text-xl font-bold mb-4">
        Actions rapides
      </h2>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        <button
          onClick={() => setActiveSection("cameras")}
          className="bg-blue-600 hover:bg-blue-700 p-5 rounded-xl text-left font-semibold"
        >
          + Gérer les caméras
          <p className="text-sm font-normal mt-2 text-blue-100">
            Ajouter ou tester une caméra
          </p>
        </button>

        <button
          onClick={() => setActiveSection("alerts")}
          className="bg-gray-800 hover:bg-gray-700 border border-gray-700 p-5 rounded-xl text-left font-semibold"
        >
          Voir les alertes
          <p className="text-sm font-normal mt-2 text-gray-400">
            Consulter les incidents détectés
          </p>
        </button>

        <button
          onClick={triggerAlert}
          className="bg-yellow-500 hover:bg-yellow-400 text-black p-5 rounded-xl text-left font-semibold"
        >
          Tester une alerte
          <p className="text-sm font-normal mt-2">
            Déclencher une alerte de test
          </p>
        </button>
      </div>
    </div>

    {/* ALERTES RÉCENTES */}
    <div>
      <div className="flex justify-between items-center mb-4">
        <h2 className="text-xl font-bold">
          Alertes récentes
        </h2>

        <button
          onClick={() => setActiveSection("alerts")}
          className="text-cyan-400 text-sm hover:text-cyan-300"
        >
          Voir toutes les alertes →
        </button>
      </div>

      {alerts.length === 0 ? (
        <p className="text-gray-400 bg-gray-800 p-5 rounded-xl">
          Aucune alerte enregistrée.
        </p>
      ) : (
        <div className="space-y-4">
          {alerts.slice(0, 3).map(renderAlert)}
        </div>
      )}
    </div>

  </div>
);

  const renderCameras = () => (
    <CameraManager />
  );

  const renderAlerts = () => (
    <div className="space-y-4">
      {alerts.length === 0 ? (
        <p className="text-gray-400 bg-gray-800 p-5 rounded-xl">
          Aucune alerte enregistrée.
        </p>
      ) : (
        alerts.map(renderAlert)
      )}
    </div>
  );

  const renderReports = () => {
    const reports = alerts.filter(
      (alert) => evidenceUrls[alert.id]?.pdf
    );

    return (
      <div className="space-y-4">
        {reports.length === 0 ? (
          <p className="text-gray-400 bg-gray-800 p-5 rounded-xl">
            Aucun rapport PDF disponible.
          </p>
        ) : (
          reports.map((report) => (
            <div
              key={report.id}
              className="bg-gray-800 border border-gray-700 rounded-xl p-5 flex flex-wrap justify-between items-center gap-4"
            >
              <div>
                <h3 className="font-semibold">
                  Rapport d'incident — {report.zone}
                </h3>
                <p className="text-sm text-gray-400 mt-1">
                  {report.timestamp}
                </p>
              </div>

              <a
                href={evidenceUrls[report.id].pdf}
                target="_blank"
                rel="noreferrer"
                className="bg-blue-600 hover:bg-blue-700 px-4 py-2 rounded-lg"
              >
                Ouvrir le rapport
              </a>
            </div>
          ))
        )}
      </div>
    );
  };

  const renderBilling = () => (
    <div className="bg-gray-800 border border-gray-700 rounded-xl p-6">
      <h2 className="text-xl font-bold mb-3">
        Informations de facturation
      </h2>

      <p className="text-gray-300">
        Votre espace de facturation sera connecté aux informations
        réelles de votre abonnement.
      </p>

      <p className="text-yellow-400 text-sm mt-4">
        Les détails de votre abonnement et de vos paiements ne sont
        pas encore disponibles dans cette interface.
      </p>
    </div>
  );

  const renderSection = () => {
    switch (activeSection) {
      case "cameras":
        return renderCameras();
      case "alerts":
        return renderAlerts();
      case "reports":
        return renderReports();
      case "billing":
        return renderBilling();
      default:
        return renderDashboard();
    }
  };

  return (
    <div className="min-h-screen bg-gray-950 text-white flex">
      <aside className="w-64 shrink-0 bg-gray-900 border-r border-gray-800 p-5 flex flex-col min-h-screen sticky top-0 h-screen">
        <div>
          <h2 className="text-2xl font-bold mb-2">
            VIDA
          </h2>

          <p className="text-xs text-gray-500 mb-10">
            SECURE AI
          </p>

          <nav className="space-y-2">
            {navigation.map((item) => (
              <button
                key={item.id}
                onClick={() => setActiveSection(item.id)}
                className={`w-full flex items-center gap-3 text-left px-4 py-3 rounded-lg transition ${
                  activeSection === item.id
                    ? "bg-blue-600 text-white"
                    : "text-gray-400 hover:bg-gray-800 hover:text-white"
                }`}
              >
                <span>{item.icon}</span>
                <span>{item.label}</span>
              </button>
            ))}
          </nav>
        </div>

        <div className="mt-auto pt-6">
          <p className="text-xs text-gray-500 mb-3 truncate">
            {email}
          </p>

          <button
            onClick={logout}
            className="w-full bg-red-600 hover:bg-red-700 p-3 rounded-lg font-semibold"
          >
            Déconnexion
          </button>
        </div>
      </aside>

      <main className="flex-1 min-w-0 p-5 md:p-8 lg:p-10">
        <header className="mb-8">
          <p className="text-sm text-green-400 mb-2">
            Espace client connecté
          </p>

          <h1 className="text-3xl font-bold">
            {sectionTitles[activeSection]}
          </h1>

          <p className="text-gray-400 mt-2">
            Bienvenue dans votre espace VIDA SECURE AI.
          </p>
        </header>

        {renderSection()}
      </main>
    </div>
  );
}

export default Dashboard;
