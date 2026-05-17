
import React from 'react';
import { Step } from '../types';

interface StepIndicatorProps {
  currentStep: Step;
}

const steps = [
  { id: Step.TITLE, label: 'DATA' },
  { id: Step.CONTENT, label: 'TEXT' },
  { id: Step.ATTACHMENTS, label: 'BIND' },
  { id: Step.FINISH, label: 'BUILD' },
];

export const StepIndicator: React.FC<StepIndicatorProps> = ({ currentStep }) => {
  return (
    <div className="flex flex-col mb-8">
      <div className="flex justify-between items-center mb-2">
        <span className="text-[10px] font-black italic text-gray-500">CORE V3.1</span>
        <span className="text-[10px] font-black italic text-[#ffb6c1]">
          {Math.round(((steps.findIndex(s => s.id === currentStep) + 1) / steps.length) * 100)}%
        </span>
      </div>
      <div className="h-1 bg-white/10 w-full rounded-full overflow-hidden">
        <div 
          className="h-full bg-[#ffb6c1] transition-all duration-500 ease-out"
          style={{ width: `${((steps.findIndex(s => s.id === currentStep) + 1) / steps.length) * 100}%` }}
        />
      </div>
      <div className="flex justify-between mt-4">
        {steps.map((step) => (
          <div 
            key={step.id} 
            className={`text-[12px] font-black italic tracking-tighter ${currentStep === step.id ? 'text-white' : 'text-white/30'}`}
          >
            {step.label}
          </div>
        ))}
      </div>
    </div>
  );
};
