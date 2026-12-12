export interface Exam {
  id: string;
  title: string;
  course_id: string | null;
  starts_at: string;
  duration_min: number;
  status: string;
  created_by: string | null;
}

export interface ExamRegistration {
  id: string;
  exam_id: string;
  user_id: string;
  group_label: string | null;
  registered_at: string;
}

export interface Allocation {
  id: string;
  exam_id: string;
  user_id: string;
  room_id: string;
  room_code: string;
  seat_label: string;
  group_label: string | null;
  full_name: string;
}

export interface SeatingPlan {
  exam_id: string;
  exam_title: string;
  total_students: number;
  rooms: Array<{
    room_id: string;
    room_code: string;
    capacity: number;
    seats: Array<{
      seat_label: string;
      user_id: string;
      full_name: string;
      group_label: string | null;
    }>;
  }>;
}
