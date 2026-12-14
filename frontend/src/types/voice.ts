import type {
  ShopCartSummary,
  ShopCompareResponse,
  ShopDemoOrder,
  ShopOrderTrackResponse,
  ShopProduct,
  ShopReview,
  ShopValidateCheckoutResponse,
} from "./commerce";

export type VoiceConnectionStatus =
  | "disconnected"
  | "connecting"
  | "connected"
  | "reconnecting"
  | "error";

export interface VoiceTranscriptItem {
  id: string;
  role: "user" | "assistant";
  text: string;
  timestamp: string;
  finished: boolean;
  interrupted?: boolean;
}

export type VoiceToolStatus =
  | "running"
  | "completed"
  | "not_found"
  | "error"
  | "cancelled";

export interface VoiceToolActivityItem {
  id: string;
  callId: string;
  toolName: string;
  status: VoiceToolStatus;
  found?: boolean;
  summary: string;
  insight?: string;
  metrics?: Record<string, string | number>;
  timestamp: string;
}

export type VoiceUiEvent =
  | {
      kind: "products_list";
      title: string;
      items: ShopProduct[];
      highlighted_product_id?: string | null;
      display_mode?: "list" | "detail";
    }
  | {
      kind: "product_detail";
      product: ShopProduct;
      reviews: ShopReview[];
    }
  | {
      kind: "product_comparison";
      products: ShopProduct[];
      highlights?: ShopCompareResponse["highlights"];
    }
  | {
      kind: "cart_updated";
      cart: ShopCartSummary;
    }
  | {
      kind: "checkout_pending";
      checkout: ShopValidateCheckoutResponse;
    }
  | {
      kind: "checkout_cancelled";
      cart: ShopCartSummary;
    }
  | {
      kind: "order_created";
      order: ShopDemoOrder;
      cart?: ShopCartSummary | null;
    }
  | {
      kind: "language_changed";
      language: string;
      source?: string;
    }
  | {
      kind: "order_status";
      data: ShopOrderTrackResponse;
    }
  | {
      kind: "viewer_control";
      action: string;
      product?: ShopProduct;
      reviews?: ShopReview[];
      model_3d_available?: boolean;
      selected_color?: string | null;
      cart?: ShopCartSummary;
    }
  | {
      kind: "preferences_updated";
      preferences: {
        preferred_color?: string | null;
        preferred_budget?: number | null;
        preferred_size?: string | null;
        preferred_category?: string | null;
        scope?: string;
      };
    };

export type VoiceServerEvent =
  | {
      type: "status";
      status: "connecting" | "connected" | "closed";
      model?: string;
    }
  | {
      type: "input_transcript";
      text: string;
      finished?: boolean;
      interim?: boolean;
    }
  | {
      type: "output_transcript";
      text: string;
      finished?: boolean;
    }
  | {
      type: "tool_status";
      call_id?: string;
      tool_name: string;
      status: VoiceToolStatus;
      found?: boolean;
      summary?: string;
      insight?: string;
      metrics?: Record<string, string | number>;
      args?: Record<string, unknown>;
    }
  | {
      type: "ui_event";
      event: VoiceUiEvent;
    }
  | {
      type: "interrupted";
    }
  | {
      type: "turn_complete";
    }
  | {
      type: "error";
      message: string;
      recoverable?: boolean;
    };