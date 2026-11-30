// Sample data for the paper & ideas API (Track 1). Add methods here as the features land.
import type { PaperApi } from "../types/paper";

export const paperFake: Omit<PaperApi, "activity"> = {
  async scholar_status() {
    return { papers: 84, key: false };
  },
};
