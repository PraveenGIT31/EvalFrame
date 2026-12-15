import React from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { CompareRunsPage } from "./pages/CompareRunsPage";
import { DashboardPage } from "./pages/DashboardPage";
import { DatasetsPage } from "./pages/DatasetsPage";
import { GoldenStudioPage } from "./pages/GoldenStudioPage";
import { RunInspectorPage } from "./pages/RunInspectorPage";
import { SuitesPage } from "./pages/SuitesPage";

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <Layout>
        <Routes>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/golden-studio" element={<GoldenStudioPage />} />
          <Route path="/datasets" element={<DatasetsPage />} />
          <Route path="/suites" element={<SuitesPage />} />
          <Route path="/runs" element={<RunInspectorPage />} />
          <Route path="/runs/:runId" element={<RunInspectorPage />} />
          <Route path="/compare" element={<CompareRunsPage />} />
        </Routes>
      </Layout>
    </BrowserRouter>
  );
};

export default App;
