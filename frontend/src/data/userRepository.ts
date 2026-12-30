import { api } from "@/lib/api";
import { LONGEST_SAVE_OUTAGE_MS, throughOutage } from "./throughOutage";
import type { UserChangesDto, UserDto } from "@/types/api";

export interface UserRepository {
  getUser(userId: string): Promise<UserDto>;
  updateUser(userId: string, changes: UserChangesDto): Promise<UserDto>;
}

export const userRepository: UserRepository = {
  getUser: (userId) => api.getUser(userId),
  updateUser: (userId, changes) =>
    throughOutage(() => api.updateUser(userId, changes), { longestMs: LONGEST_SAVE_OUTAGE_MS }),
};
