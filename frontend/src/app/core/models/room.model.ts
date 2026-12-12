export interface Room {
  id: string;
  code: string;
  building: string;
  capacity: number;
  features: string[];
  camera: boolean;
  active: boolean;
  available?: boolean | null;
}
