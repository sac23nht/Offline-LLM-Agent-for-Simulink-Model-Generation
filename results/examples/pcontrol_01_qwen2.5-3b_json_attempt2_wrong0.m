model = 'm';
new_system(model);
add_block('simulink/Sources/Step', [model '/Step19']);
set_param([model '/Step19'], 'Time', '0', 'Before', '1');
add_block('simulink/Math Operations/Sum', [model '/Sum19']);
set_param([model '/Sum19'], 'Inputs', '+-');
add_block('simulink/Math Operations/Gain', [model '/Gain19']);
set_param([model '/Gain19'], 'Gain', '5');
add_block('simulink/Continuous/Integrator', [model '/Integrator19']);
set_param([model '/Integrator19'], 'InitialCondition', '0');
add_block('simulink/Sinks/To Workspace', [model '/Out19']);
set_param([model '/Out19'], 'VariableName', 'y', 'SaveFormat', 'Array');
add_line(model, 'Step19/1', 'Sum19/1');
add_line(model, 'Sum19/1', 'Gain19/1');
add_line(model, 'Gain19/1', 'Integrator19/1');
add_line(model, 'Integrator19/1', 'Sum19/2');
set_param(model, 'StopTime', '2.0');
sim(model);


if ~exist('y','var')
    vars = whos;
    for k = 1:numel(vars)
        if strcmp(vars(k).class, 'Simulink.SimulationOutput')
            try
                o = eval(vars(k).name);
                y = o.get('y');
                break
            catch
            end
        end
    end
end
if exist('y','var')
    save('result.mat','y');
end
