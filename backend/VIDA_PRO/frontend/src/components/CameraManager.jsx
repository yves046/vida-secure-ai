
import { useEffect, useState } from "react";
import API from "../api";

function CameraManager() {
  const [cameras, setCameras] = useState([]);
  const [updatingCameraId, setUpdatingCameraId] = useState(null);
  const [testingCameraId, setTestingCameraId] = useState(null);
  const [deletingCameraId, setDeletingCameraId] = useState(null);
  const [isAddingCamera, setIsAddingCamera] = useState(false);
  const [isSavingEdit, setIsSavingEdit] = useState(false);
  const [message, setMessage] = useState("");

  const [cameraName, setCameraName] = useState("");
  const [siteName, setSiteName] = useState("");
  const [location, setLocation] = useState("");
  const [rtspUrl, setRtspUrl] = useState("");

  const [editingCameraId, setEditingCameraId] = useState(null);
  const [editForm, setEditForm] = useState({
    camera_name: "",
    site_name: "",
    location: "",
    rtsp_url: "",
  });

  const getHeaders = () => ({
    Authorization: `Bearer ${localStorage.getItem("token")}`,
  });

  const loadCameras = async () => {
    try {
      const res = await API.get("/cameras", {
        headers: getHeaders(),
      });

      setCameras(res.data);
    } catch (err) {
      console.error("Erreur chargement caméras :", err);
      setMessage(
        err.response?.data?.detail ||
        "Impossible de charger les caméras."
      );
    }
  };

  const addCamera = async () => {
    if (!cameraName.trim() || !rtspUrl.trim()) {
      setMessage("Le nom et l'URL RTSP sont obligatoires.");
      return;
    }

    try {
      setIsAddingCamera(true);
      setMessage("");

      await API.post(
        "/cameras",
        {
          camera_name: cameraName.trim(),
          site_name: siteName.trim(),
          location: location.trim(),
          rtsp_url: rtspUrl.trim(),
        },
        {
          headers: getHeaders(),
        }
      );

      setCameraName("");
      setSiteName("");
      setLocation("");
      setRtspUrl("");

      setMessage("Caméra ajoutée avec succès.");
      await loadCameras();
    } catch (err) {
      console.error("Erreur ajout caméra :", err);
      setMessage(
        err.response?.data?.detail ||
        "Impossible d'ajouter la caméra."
      );
    } finally {
      setIsAddingCamera(false);
    }
  };

  const startEditing = (camera) => {
    setEditingCameraId(camera.id);
    setEditForm({
      camera_name: camera.camera_name || "",
      site_name: camera.site_name || "",
      location: camera.location || "",
      rtsp_url: "",
    });
    setMessage("");
  };

  const cancelEditing = () => {
    setEditingCameraId(null);
    setEditForm({
      camera_name: "",
      site_name: "",
      location: "",
      rtsp_url: "",
    });
  };

  const saveCameraChanges = async (cameraId) => {
    if (!editForm.camera_name.trim()) {
      setMessage("Le nom de la caméra est obligatoire.");
      return;
    }

    try {
      setIsSavingEdit(true);
      setMessage("");

      await API.put(
        `/cameras/${cameraId}`,
        {
          camera_name: editForm.camera_name.trim(),
          site_name: editForm.site_name.trim(),
          location: editForm.location.trim(),
          ...(editForm.rtsp_url.trim()
            ? { rtsp_url: editForm.rtsp_url.trim() }
            : {}),
        },
        {
          headers: getHeaders(),
        }
      );

      setMessage("Caméra modifiée avec succès.");
      cancelEditing();
      await loadCameras();
    } catch (err) {
      console.error("Erreur modification caméra :", err);
      setMessage(
        err.response?.data?.detail ||
        "Impossible de modifier la caméra."
      );
    } finally {
      setIsSavingEdit(false);
    }
  };

  const deleteCamera = async (camera) => {
    const confirmed = window.confirm(
      `Voulez-vous vraiment supprimer la caméra "${camera.camera_name}" ? Cette action est irréversible.`
    );

    if (!confirmed) return;

    try {
      setDeletingCameraId(camera.id);
      setMessage("");

      await API.delete(`/cameras/${camera.id}`, {
        headers: getHeaders(),
      });

      setCameras((previous) =>
        previous.filter((item) => item.id !== camera.id)
      );

      if (editingCameraId === camera.id) {
        cancelEditing();
      }

      setMessage("Caméra supprimée avec succès.");
    } catch (err) {
      console.error("Erreur suppression caméra :", err);
      setMessage(
        err.response?.data?.detail ||
        "Impossible de supprimer la caméra."
      );
    } finally {
      setDeletingCameraId(null);
    }
  };

  const toggleCameraEnabled = async (camera) => {
    try {
      setUpdatingCameraId(camera.id);
      setMessage("");

      await API.put(
        `/cameras/${camera.id}`,
        {
          is_enabled: !camera.is_enabled,
        },
        {
          headers: getHeaders(),
        }
      );

      await loadCameras();
      setMessage("État de surveillance mis à jour.");
    } catch (err) {
      console.error("Erreur modification caméra :", err);
      setMessage(
        err.response?.data?.detail ||
        "Impossible de modifier l'état de la caméra."
      );
    } finally {
      setUpdatingCameraId(null);
    }
  };

  const testCamera = async (camera) => {
    try {
      setTestingCameraId(camera.id);
      setMessage("");

      const res = await API.post(
        `/cameras/${camera.id}/test`,
        {},
        {
          headers: getHeaders(),
        }
      );

      setMessage(res.data.message);
      await loadCameras();
    } catch (err) {
      console.error("Erreur test caméra :", err);
      setMessage(
        err.response?.data?.detail ||
        "Impossible de tester la caméra."
      );
    } finally {
      setTestingCameraId(null);
    }
  };

  useEffect(() => {
    loadCameras();
  }, []);

  const inputClass =
    "w-full p-3 rounded-lg bg-gray-800 border border-gray-700 text-white mb-3 focus:outline-none focus:border-blue-500";

  return (
    <div className="mt-2">
      <h2 className="text-2xl font-bold mb-5">
        Caméras
      </h2>

      {message && (
        <div
          role="status"
          className="mb-5 p-3 rounded-lg bg-blue-500/10 border border-blue-500/30 text-blue-300"
        >
          {message}
        </div>
      )}

      <div className="bg-gray-900 p-6 rounded-xl mb-8 border border-gray-700">
        <h3 className="text-xl font-bold mb-4">
          Ajouter une caméra
        </h3>

        <input
          type="text"
          placeholder="Nom de la caméra"
          value={cameraName}
          onChange={(e) => setCameraName(e.target.value)}
          className={inputClass}
        />

        <input
          type="text"
          placeholder="Site (ex. Entrepôt principal)"
          value={siteName}
          onChange={(e) => setSiteName(e.target.value)}
          className={inputClass}
        />

        <input
          type="text"
          placeholder="Emplacement (ex. Entrée nord)"
          value={location}
          onChange={(e) => setLocation(e.target.value)}
          className={inputClass}
        />

        <input
          type="text"
          placeholder="URL RTSP"
          value={rtspUrl}
          onChange={(e) => setRtspUrl(e.target.value)}
          className={inputClass}
        />

        <button
          onClick={addCamera}
          disabled={isAddingCamera}
          className="bg-blue-600 hover:bg-blue-700 disabled:bg-gray-600 px-5 py-3 rounded-lg font-semibold"
        >
          {isAddingCamera
            ? "Ajout en cours..."
            : "Ajouter la caméra"}
        </button>
      </div>

      {cameras.length === 0 ? (
        <p className="text-gray-400">
          Aucune caméra enregistrée.
        </p>
      ) : (
        <div className="space-y-4">
          {cameras.map((cam) => (
            <div
              key={cam.id}
              className="bg-gray-800 rounded-xl p-5 border border-gray-700"
            >
              {editingCameraId === cam.id ? (
                <div>
                  <h3 className="text-xl font-bold mb-4">
                    Modifier la caméra
                  </h3>

                  <input
                    type="text"
                    placeholder="Nom de la caméra"
                    value={editForm.camera_name}
                    onChange={(e) =>
                      setEditForm({
                        ...editForm,
                        camera_name: e.target.value,
                      })
                    }
                    className={inputClass}
                  />

                  <input
                    type="text"
                    placeholder="Site"
                    value={editForm.site_name}
                    onChange={(e) =>
                      setEditForm({
                        ...editForm,
                        site_name: e.target.value,
                      })
                    }
                    className={inputClass}
                  />

                  <input
                    type="text"
                    placeholder="Emplacement"
                    value={editForm.location}
                    onChange={(e) =>
                      setEditForm({
                        ...editForm,
                        location: e.target.value,
                      })
                    }
                    className={inputClass}
                  />

                  <input
                    type="text"
                    placeholder="Nouvelle URL RTSP (facultatif)"
                    value={editForm.rtsp_url}
                    onChange={(e) =>
                      setEditForm({
                        ...editForm,
                        rtsp_url: e.target.value,
                      })
                    }
                    className={inputClass}
                  />

                  <p className="text-xs text-gray-400 -mt-1 mb-3">
                    {cam.rtsp_configured
                      ? "Une adresse RTSP est déjà configurée. Laissez ce champ vide pour la conserver."
                      : "Aucune adresse RTSP n'est actuellement configurée."}
                  </p>

                  <div className="flex flex-wrap gap-3">
                    <button
                      onClick={() => saveCameraChanges(cam.id)}
                      disabled={isSavingEdit}
                      className="bg-green-600 hover:bg-green-700 disabled:bg-gray-600 px-4 py-2 rounded-lg font-semibold"
                    >
                      {isSavingEdit
                        ? "Enregistrement..."
                        : "Enregistrer"}
                    </button>

                    <button
                      onClick={cancelEditing}
                      disabled={isSavingEdit}
                      className="bg-gray-600 hover:bg-gray-700 px-4 py-2 rounded-lg font-semibold"
                    >
                      Annuler
                    </button>
                  </div>
                </div>
              ) : (
                <>
                  <div className="flex flex-wrap justify-between gap-3">
                    <h3 className="text-xl font-bold">
                      {cam.camera_name}
                    </h3>

                    <span
                      className={`px-3 py-1 rounded-full text-xs font-semibold ${
                        cam.status === "ACTIVE"
                          ? "bg-green-500/20 text-green-400"
                          : "bg-red-500/20 text-red-400"
                      }`}
                    >
                      {cam.status === "ACTIVE"
                        ? "EN LIGNE"
                        : "HORS LIGNE"}
                    </span>
                  </div>

                  <p className="text-gray-300 mt-3">
                    Site : {cam.site_name || "Non renseigné"}
                  </p>

                  <p className="text-gray-300">
                    Emplacement : {cam.location || "Non renseigné"}
                  </p>

                  <p className="mt-4">
                    <span className="text-gray-400">
                      Surveillance :
                    </span>{" "}
                    <span
                      className={
                        cam.is_enabled
                          ? "text-green-400 font-semibold"
                          : "text-gray-400 font-semibold"
                      }
                    >
                      {cam.is_enabled
                        ? "ACTIVÉE"
                        : "DÉSACTIVÉE"}
                    </span>
                  </p>

                  <div className="flex flex-wrap gap-3 mt-5">
                    <button
                      onClick={() => testCamera(cam)}
                      disabled={
                        testingCameraId === cam.id ||
                        updatingCameraId === cam.id ||
                        deletingCameraId === cam.id
                      }
                      className="px-4 py-2 rounded-lg font-semibold bg-blue-600 hover:bg-blue-700 disabled:bg-gray-600"
                    >
                      {testingCameraId === cam.id
                        ? "Test en cours..."
                        : "Tester la connexion"}
                    </button>

                    <button
                      onClick={() => toggleCameraEnabled(cam)}
                      disabled={
                        updatingCameraId === cam.id ||
                        testingCameraId === cam.id ||
                        deletingCameraId === cam.id
                      }
                      className={`px-4 py-2 rounded-lg font-semibold ${
                        updatingCameraId === cam.id ||
                        testingCameraId === cam.id
                          ? "bg-gray-600"
                          : cam.is_enabled
                            ? "bg-orange-600 hover:bg-orange-700"
                            : "bg-green-600 hover:bg-green-700"
                      }`}
                    >
                      {updatingCameraId === cam.id
                        ? "Modification..."
                        : cam.is_enabled
                          ? "Désactiver la surveillance"
                          : "Activer la surveillance"}
                    </button>

                    <button
                      onClick={() => startEditing(cam)}
                      disabled={deletingCameraId === cam.id}
                      className="px-4 py-2 rounded-lg font-semibold bg-gray-600 hover:bg-gray-500 disabled:opacity-50"
                    >
                      Modifier
                    </button>

                    <button
                      onClick={() => deleteCamera(cam)}
                      disabled={
                        deletingCameraId === cam.id ||
                        updatingCameraId === cam.id ||
                        testingCameraId === cam.id
                      }
                      className="px-4 py-2 rounded-lg font-semibold bg-red-600 hover:bg-red-700 disabled:bg-gray-600"
                    >
                      {deletingCameraId === cam.id
                        ? "Suppression..."
                        : "Supprimer"}
                    </button>
                  </div>
                </>
              )}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default CameraManager;
