import { useState } from "react";
import API from "./api";

export default function Login() {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");

  const login = async () => {
  try {
    const body = `username=${encodeURIComponent(email)}&password=${encodeURIComponent(password)}`;

    const res = await API.post("/login", body, {
      headers: {
        "Content-Type": "application/x-www-form-urlencoded",
      },
    });

    const data = res.data;


    if (data.access_token) {
      localStorage.setItem("token", data.access_token);
      window.location.href = "/dashboard";
    } else {
      alert("Réponse de connexion invalide");
    }

  } catch (err) {
    console.log(err);
    alert("Erreur réseau");
  }
};

  return (
    <div className="min-h-screen bg-black flex justify-center items-center">
      <div className="bg-zinc-900 p-8 rounded-xl w-96">
        <h1 className="text-white text-2xl mb-6">Connexion VIDA</h1>

        <input
          className="w-full p-3 mb-3 rounded"
          placeholder="Email"
          onChange={(e) => setEmail(e.target.value)}
        />

        <input
          type="password"
          className="w-full p-3 mb-4 rounded"
          placeholder="Mot de passe"
          onChange={(e) => setPassword(e.target.value)}
        />

        <button
          onClick={login}
          className="w-full bg-blue-600 text-white p-3 rounded"
        >
          Se connecter
        </button>
      </div>
    </div>
  );
}
