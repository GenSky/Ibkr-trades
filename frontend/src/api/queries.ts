import {
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query';
import {
  createAdjustment,
  getCalendar,
  getDay,
  getImportDetail,
  getImports,
  getMeta,
  uploadImport,
  type AdjustmentInput,
  type CalendarFilters,
} from './client';

export function useMeta() {
  return useQuery({
    queryKey: ['meta'],
    queryFn: getMeta,
    staleTime: 60_000,
  });
}

export function useCalendar(year: number, month: number, filters: CalendarFilters) {
  return useQuery({
    queryKey: ['calendar', year, month, filters],
    queryFn: () => getCalendar(year, month, filters),
    placeholderData: (prev) => prev,
  });
}

export function useDay(date: string | null, filters: CalendarFilters) {
  return useQuery({
    queryKey: ['day', date, filters],
    queryFn: () => getDay(date as string, filters),
    enabled: date !== null,
  });
}

export function useImports() {
  return useQuery({
    queryKey: ['imports'],
    queryFn: getImports,
  });
}

export function useImportDetail(id: number | null) {
  return useQuery({
    queryKey: ['import', id],
    queryFn: () => getImportDetail(id as number),
    enabled: id !== null,
  });
}

export function useUploadImport() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => uploadImport(file),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['imports'] });
      void queryClient.invalidateQueries({ queryKey: ['meta'] });
      void queryClient.invalidateQueries({ queryKey: ['calendar'] });
      void queryClient.invalidateQueries({ queryKey: ['day'] });
    },
  });
}

export function useCreateAdjustment() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (input: AdjustmentInput) => createAdjustment(input),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ['day'] });
      void queryClient.invalidateQueries({ queryKey: ['calendar'] });
      void queryClient.invalidateQueries({ queryKey: ['adjustments'] });
    },
  });
}
