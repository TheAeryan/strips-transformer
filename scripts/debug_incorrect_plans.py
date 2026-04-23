"""
Just a script I created to debug my planning code.
We compare the applicability predictions of 1) the hidden domain D, 2) the learned domain D', 3) and the transformer (which are stored in a YAML file)
"""

# WE ASSUME THIS SCRIPT IS RAN FROM THE BASE FOLDER OF THE REPOSITORY

from pathlib import Path
import yaml
import sys
import json
import os
from yaml.nodes import SequenceNode, MappingNode
import re
from lifted_pddl import Parser
from copy import deepcopy


def _substitute_pars_in_action_names(domain_str, left='___', right='---'):
    """
    Auxiliary function used to substitute "( )" in action names in domain_str by "___ ---", since taski and pyperplan otherwise have trouble parsing.
    """
    def _replace_action_name_parens(match):
        """
        Used to replace "()" by "___ and ---" in action names in the learned domain.
        """
        ws = match.group(1)
        name = match.group(2)
        name_fixed = name.replace("(", left).replace(")", right)
        return f"(:action{ws}{name_fixed}"
    
    pattern = re.compile(r"\(:action(\s+)(.*?)(?=\s*:parameters\b)", re.DOTALL)
    domain_str_modified = pattern.sub(_replace_action_name_parens, domain_str)

    return domain_str_modified

def parse_learned_domain_and_set_all_true(learned_domain_path):
    with open(learned_domain_path, 'r') as f:
        learned_domain_str = f.read()

    # Substitute '()' by '___ ---' in action names
    learned_domain_str_modified = _substitute_pars_in_action_names(learned_domain_str)

    # Save the modified name to disk
    tmp_path = learned_domain_path.with_name("tmp_domain.pddl")
    with open(tmp_path, 'w') as f:
        f.write(learned_domain_str_modified)

    # Parse the modified, learned domain
    learned_parser = Parser()
    learned_parser.parse_domain(tmp_path) # We read the domain file with '___ ---' in action names

    # We substitute back '___ and ---' by '()' in action names
    correct_actions = set( (a[0].replace('___','(').replace('---',')'), a[1], a[2], a[3])   for a in learned_parser.actions)
    learned_parser.actions = correct_actions

    # Since the domain is grounded there is no problem to parse, so we set empty objects and goals, and set the atoms to the predicates
    learned_parser.object_names = []
    learned_parser.object_types = []
    learned_parser.goals = set()
    learned_parser.atoms = deepcopy(learned_parser.predicates) # All-true init state

    os.remove(tmp_path) # Finally, remove the temporary domain

    return learned_parser


TAG = "tag:yaml.org,2002:python/object/new:src.constants_and_utils.FlowStyleList"

class FlowStyleListLoader(yaml.SafeLoader):
    pass

def flow_style_list_constructor(loader, node):
    # The YAML tag is attached to a node that might be a sequence or a mapping,
    # depending on how PyYAML dumped the object.
    if isinstance(node, SequenceNode):
        # Treat as simple list
        return loader.construct_sequence(node)
    elif isinstance(node, MappingNode):
        # Treat as plain dict; you can later inspect/convert as needed
        mapping = loader.construct_mapping(node)
        return mapping
    else:
        # Fallback: just construct as generic object
        return loader.construct_object(node)

FlowStyleListLoader.add_constructor(TAG, flow_style_list_constructor)



# transformer predictions (test results)
path_test_results = Path('experiments/logistics_2c_small_train_l50_500000_200_problems_p=30_i=u_lr=1.0e-02_b=512_g=0_wc=0_gc=0_bce=0.9-3.0_its=200000_val=10000_s=2/logistics_2c_small_train_l50_500000_200_problems_invalid_plans.yaml')

# Planning folder with the generated and translated problems
planning_folder = Path('experiments/logistics_2c_small_train_l50_500000_200_problems_p=30_i=u_lr=1.0e-02_b=512_g=0_wc=0_gc=0_bce=0.9-3.0_its=200000_val=10000_s=2/planning_backup')

# Path to the generated problems
dataset_problems_folder = Path('data/dataset_problems')
# TODO -> also evaluate plan from translated problems?

# Path to the dataset with the invalid plans -> this dataset is the one we obtain the tranformer predictions for (path_test_results)
path_dataset = Path('data/datasets/logistics_2c_small_train_l50_500000_200_problems_invalid_plans.yaml')

# Hidden domain path D
hidden_domain_path = Path('data/domains/logistics.pddl')

# Learned domain path D'
learned_domain_path = Path('experiments/logistics_2c_small_train_l50_500000_200_problems_p=30_i=u_lr=1.0e-02_b=512_g=0_wc=0_gc=0_bce=0.9-3.0_its=200000_val=10000_s=2/learned_domain.pddl')

# Load traces
with open(path_dataset, 'r') as f:
    dataset_data = yaml.load(f, Loader=yaml.SafeLoader)

traces_to_init = dataset_data['valid_traces']
num_actions_to_init = [len(t) for t in traces_to_init]
complete_traces = dataset_data['invalid_traces']

# Obtain the traces from the init state of each problem (sub_plan in translate_and_plan.py)
traces_from_init = [complete_t[n:] for n, complete_t in zip(num_actions_to_init, complete_traces)]

# Load transformer predictions
with open(path_test_results, 'r') as f:
    prediction_data = yaml.load(f, Loader=FlowStyleListLoader)
            
transformer_predictions_ = [list(x.values())[0] for x in prediction_data['predictions']]
transformer_predictions_traces_to_init = transformer_predictions_[:len(traces_to_init)]
transformer_predictions_complete_traces = transformer_predictions_[len(traces_to_init):]
transformer_predictions_traces_from_init = [p[n:] for n, p in zip(num_actions_to_init, transformer_predictions_complete_traces)]

# Load the problem associated with each trace -> THESE PROBLEMS ARE FOR THE INIT STATE OF EACH TRACE
info_path = path_dataset.with_name(path_dataset.stem + '_info.json')

with open(info_path, 'r') as f:
    dataset_info = json.load(f)

dataset_problem_names = dataset_info['dataset_problems']
translated_problem_names = dataset_info['translated_problems']

# <PREDICTIONS FOR THE WHOLE TRACES (to init state + plan)>
# For the hidden domain we use the dataset problem and for the learned domain the all-true init state

# <OBTAIN THE PREDICTIONS WITH THE HIDDEN AND LEARNED DOMAINS>
hidden_domain_predictions = []
learned_domain_predictions = []
translated_traces = []

for curr_trace, curr_problem in zip(complete_traces, dataset_problem_names):
    # <Hidden domain>
    curr_problem_path = dataset_problems_folder / f'{curr_problem}.pddl'
    hidden_parser = Parser()
    hidden_parser.parse_domain(hidden_domain_path)
    hidden_parser.parse_problem(curr_problem_path) # We parse the init state problem associated with the trace

    # We print the problem info and init state
    # print("-------------- TRACE ----------------")
    # print("> Problem object names:", hidden_parser.object_names)
    # print("> Problem object types:", hidden_parser.object_types)
    # print("> Init state of trace:", [(a[0], tuple(hidden_parser.get_object_name(ind) for ind in a[1])) for a in hidden_parser.atoms])
    # BIEN -> es el estado inicial del problema asociado

    # <Learned domain>
    learned_parser = parse_learned_domain_and_set_all_true(learned_domain_path)
    
    curr_hidden_preds = []
    curr_learned_preds = []
    translated_trace = []
    
    for curr_action in curr_trace:
        # <Hidden domain>
        # Represent curr_action in the correct encoding
        curr_action_name = curr_action[:curr_action.find('(')] # What comes before '('
        _params = curr_action[curr_action.find('(')+1:curr_action.find(')')].split('_')
        curr_action_params = tuple(int(p) for p in _params) if _params != [''] else []

        translated_trace.append((curr_action_name, tuple(hidden_parser.get_object_name(ind) for ind in curr_action_params)))

        app_hidden = hidden_parser.is_action_applicable(curr_action_name, curr_action_params)
        curr_hidden_preds.append(0 if app_hidden else 1)

        hidden_parser.set_current_state(hidden_parser.get_next_state(curr_action_name, curr_action_params, check_action_applicability=False))

        # <Learned domain>
        app_learned = learned_parser.is_action_applicable(curr_action, tuple())
        curr_learned_preds.append(0 if app_learned else 1)

        learned_parser.set_current_state(learned_parser.get_next_state(curr_action, tuple(), check_action_applicability=False))


    hidden_domain_predictions.append(curr_hidden_preds)
    learned_domain_predictions.append(curr_learned_preds)
    translated_traces.append(translated_trace)

# <PREDICTIONS FOR THE TRACES FROM ONLY THE INITIAL STATE OF THE TRANSLATED PROBLEMS>
# For the hidden domain we use the generated problem and for the learned domain the translated problem

# <OBTAIN THE PREDICTIONS WITH THE HIDDEN AND LEARNED DOMAINS>
hidden_domain_predictions_partial = []
learned_domain_predictions_partial = []
translated_traces_partial = []

for curr_trace, curr_problem in zip(traces_from_init, translated_problem_names):
    trans_problem_path = planning_folder / curr_problem # Translated problem -> learned domain
    gen_problem_path = trans_problem_path.with_name(trans_problem_path.name.replace('translated', 'generated')) # Generated problem -> hidden domain

    # <Hidden domain>
    hidden_parser = Parser()
    hidden_parser.parse_domain(hidden_domain_path)
    hidden_parser.parse_problem(gen_problem_path)

    # We print the problem info and init state
    # print("\n-------------- PARTIAL TRACE ----------------\n")
    # print(">>> Hidden parser\n")
    # print("> Problem object names:", hidden_parser.object_names)
    # print("> Problem object types:", hidden_parser.object_types)
    # print(f"> Init state of partial trace (given by {gen_problem_path.name}):", [(a[0], tuple(hidden_parser.get_object_name(ind) for ind in a[1])) for a in hidden_parser.atoms])

    # <Learned domain>
    learned_parser = parse_learned_domain_and_set_all_true(learned_domain_path) # This way we easily parse the domain, and then parse the translated problem
    learned_parser.parse_problem(trans_problem_path)

    # print(">>> Learned parser\n")
    # print("> Problem object names:", learned_parser.object_names)
    # print("> Problem object types:", learned_parser.object_types)
    # print(f"> Init state of partial trace (given by {trans_problem_path.name}):", [a for a in learned_parser.atoms]) # -> CORRECTO

    curr_hidden_preds = []
    curr_learned_preds = []
    translated_trace = []
    
    for curr_action in curr_trace:
        # <Hidden domain>
        # Represent curr_action in the correct encoding
        curr_action_name = curr_action[:curr_action.find('(')] # What comes before '('
        _params = curr_action[curr_action.find('(')+1:curr_action.find(')')].split('_')
        curr_action_params = tuple(int(p) for p in _params) if _params != [''] else []

        translated_trace.append((curr_action_name, tuple(hidden_parser.get_object_name(ind) for ind in curr_action_params)))

        app_hidden = hidden_parser.is_action_applicable(curr_action_name, curr_action_params)
        curr_hidden_preds.append(0 if app_hidden else 1)

        hidden_parser.set_current_state(hidden_parser.get_next_state(curr_action_name, curr_action_params, check_action_applicability=False))

        # <Learned domain>
        app_learned = learned_parser.is_action_applicable(curr_action, tuple())
        curr_learned_preds.append(0 if app_learned else 1)

        learned_parser.set_current_state(learned_parser.get_next_state(curr_action, tuple(), check_action_applicability=False))


    hidden_domain_predictions_partial.append(curr_hidden_preds)
    learned_domain_predictions_partial.append(curr_learned_preds)
    translated_traces_partial.append(translated_trace)



# IMPRIMO LAS TRAZAS

# print("\n --------------- RESULTADOS PARA TRAZA 0 COMPLETA ---------------------")
# print("\n> Trace:", complete_traces[0])
# print("\n> Trace translated:", translated_traces[0])
# print("\n> App_hidden_domain:", hidden_domain_predictions[0]) # MAL -> solo debería ser no aplicable la última acción pero las demás todas aplicables!!
# print("\n> App_learned_domain:", learned_domain_predictions[0])
# print("\n> App_transformer:", transformer_predictions_complete_traces[0])
# print("\n> App_transformer == App_learned_domain:", str(learned_domain_predictions[0]==transformer_predictions_complete_traces[0]))

# # Same as above but only for the subset of the plan to the init state

# for i in range(1):
#     print(f"\n\n --------------- RESULTADOS PARA TRAZA {i} TO INIT ---------------------")
#     print("\n> Trace:", complete_traces[i][:num_actions_to_init[i]])
#     print("\n> Trace translated:", translated_traces[i][:num_actions_to_init[i]])
#     print("\n> App_hidden_domain:", hidden_domain_predictions[i][:num_actions_to_init[i]])
#     print("\n> App_learned_domain:", learned_domain_predictions[i][:num_actions_to_init[i]])
#     print("\n> App_transformer:", transformer_predictions_complete_traces[i][:num_actions_to_init[i]])
#     print("\n> App_transformer == App_learned_domain:", str(learned_domain_predictions[i][:num_actions_to_init[i]]==transformer_predictions_complete_traces[i][:num_actions_to_init[i]]))


# print("\n --------------- RESULTADOS PARA TRAZA 0 FROM INIT (from init state of generated/translated problem) ---------------------")
# print("\n> Trace:", traces_from_init[0])
# print("\n> Trace translated:", translated_traces_partial[0])
# print("\n> App_hidden_domain:", hidden_domain_predictions_partial[0])
# print("\n> App_learned_domain:", learned_domain_predictions_partial[0])
# print("\n> App_transformer:", transformer_predictions_traces_from_init[0])
# print("\n> App_transformer == App_learned_domain:", str(learned_domain_predictions_partial[0]==transformer_predictions_traces_from_init[0]))





# >>>> Check that results for to_init + results from_init equal complete results

whole_traces = [t1+t2 for t1, t2 in zip(traces_to_init, traces_from_init)]
whole_transformer_predictions = [p1+p2 for p1, p2 in zip(transformer_predictions_traces_to_init, transformer_predictions_traces_from_init)]
whole_hidden_domain_predictions = [p_comp[:n]+p_from_init for p_comp, p_from_init, n in zip(hidden_domain_predictions, hidden_domain_predictions_partial, num_actions_to_init)]
whole_learned_domain_predictions = [p_comp[:n]+p_from_init for p_comp, p_from_init, n in zip(learned_domain_predictions, learned_domain_predictions_partial, num_actions_to_init)]

# We check that they are equal to the results for the entire traces (from_init + to_init should be complete)
print("> whole_traces correct?:", str(all(t1==t2 for t1,t2 in zip(whole_traces, complete_traces)))) # True
print("> whole_transformer_predictions correct?:", str(all(t1==t2 for t1,t2 in zip(whole_transformer_predictions, transformer_predictions_complete_traces)))) # True
print("> whole_hidden_domain_predictions correct?:", str(all(t1==t2 for t1,t2 in zip(whole_hidden_domain_predictions, hidden_domain_predictions)))) # False!
print("> whole_learned_domain_predictions correct?:", str(all(t1==t2 for t1,t2 in zip(whole_learned_domain_predictions, learned_domain_predictions)))) # False!

for i in range(len(complete_traces)):
    print(f"\n\n >> Trace {i} <<")

    print("\n> Hidden domain predictions complete:", hidden_domain_predictions[i])
    print("> Hidden domain predictions from init:", hidden_domain_predictions_partial[i])

    print("\n> Learned domain predictions complete:", learned_domain_predictions[i])
    print("> Learned domain predictions from init:", learned_domain_predictions_partial[i]) # Always predicts all-zero because the planner "believes" the plan is executable! (given the translated problem)



# > Check that we get to the same state by 1) executing actions from the start (dataset problem/all-true init state) and 2) parsing the associated problem (generated/translated problem)

hidden_states_from_traces, hidden_states_from_problems = [], []
learned_states_from_traces, learned_states_from_problems = [], []

for curr_trace, curr_dataset_problem, curr_translated_problem in zip(traces_to_init, dataset_problem_names, translated_problem_names):
    hidden_parser = Parser()
    hidden_parser.parse_domain(hidden_domain_path)
    hidden_parser.parse_problem(dataset_problems_folder / f'{curr_dataset_problem}.pddl') # We parse the init state problem associated with the trace

    learned_parser = parse_learned_domain_and_set_all_true(learned_domain_path) # all-true init state

    # Execute trace to init state
    for curr_action in curr_trace:
        # Represent curr_action in the correct encoding for the hidden domain
        curr_action_name = curr_action[:curr_action.find('(')] # What comes before '('
        _params = curr_action[curr_action.find('(')+1:curr_action.find(')')].split('_')
        curr_action_params = tuple(int(p) for p in _params) if _params != [''] else []

        if not hidden_parser.is_action_applicable(curr_action_name, curr_action_params):
            raise Exception("Inapplicable action for the hidden parser!") # traces_to_init should always be applicable!
        if not learned_parser.is_action_applicable(curr_action, tuple()): 
            raise Exception("Inapplicable action for the learned parser!") # traces_to_init should always be applicable!

        hidden_parser.set_current_state(hidden_parser.get_next_state(curr_action_name, curr_action_params, check_action_applicability=False))
        learned_parser.set_current_state(learned_parser.get_next_state(curr_action, tuple(), check_action_applicability=False))

    # Check if the state we arrived at is the same as the corresponding generated/translated problem
    # NOTE!!: what about those learned atoms that are not in effects!!!
    hidden_states_from_traces.append(deepcopy(hidden_parser.atoms))
    learned_states_from_traces.append(deepcopy(learned_parser.atoms))

    trans_problem_path = planning_folder / curr_translated_problem
    gen_problem_path = trans_problem_path.with_name(trans_problem_path.name.replace('translated', 'generated')) 

    new_hidden_parser = Parser()
    new_hidden_parser.parse_domain(hidden_domain_path)
    new_hidden_parser.parse_problem(gen_problem_path)

    new_learned_parser = parse_learned_domain_and_set_all_true(learned_domain_path)
    new_learned_parser.parse_problem(trans_problem_path)

    hidden_states_from_problems.append(deepcopy(new_hidden_parser.atoms))
    learned_states_from_problems.append(deepcopy(new_learned_parser.atoms))


print("\n\n>>>>>>>> Equality between traces to init and parsed problems")
print("> Hidden domain:", [str(s_trace==s_problem) for s_trace,s_problem in zip(hidden_states_from_traces, hidden_states_from_problems)])
print("> Learned domain:", [str(s_trace==s_problem) for s_trace,s_problem in zip(learned_states_from_traces, learned_states_from_problems)])

# NO SON IGUALES EN NINGÚN CASO!!
# Compruebo para la traza 0!

# objects = hidden_parser.objects
print("\n\n")
print(dataset_problem_names[0])
print(translated_problem_names[0])
print([(a[:a.find('(')], tuple(hidden_parser.get_object_name(int(p)) for p in a[a.find('(')+1:a.find(')')].split('_'))) for a in traces_to_init[0]]) # We translate the actions

print([(atom[0], tuple(hidden_parser.get_object_name(ind) for ind in atom[1])) for atom in hidden_states_from_traces[0]])
print([(atom[0], tuple(hidden_parser.get_object_name(ind) for ind in atom[1])) for atom in hidden_states_from_problems[0]]) # Es el estado inicial del problema problem_66_generated.pddl -> correcto

# EL ESTADO CORRECTO ES EL DE LA TRAZA (hidden_states_from_traces[0]) -> El problema problem_66_generated.pddl no es al estado inicial al que se llega tras ejecutar la traza!!!
# Dada la traza, el paquete p1 debe estar en l10 y no dentro del truck!


# ----------- NEW ANALYSIS

"""
    - Los problemas generados están bien! -> Cuando leo de disco los problemas generados, el init state y el goal se corresponden con las keys del state_mapping!!!

 

    - TODO:
        - Comprobar que las trayectorias se corresponden también con el estado inicial y goal de los problemas traducidos!!!
            - Tengo que ver qué hago con los átomos no relevantes
        - Asegurarme en translate_problems() que se interpretan bien los índices!! -> hidden_atoms_to_idx y idx_to_learned_atoms
"""



"""
    - Tengo que asegurarme que el estado final tras la traza y el estado del problema generado sea igual para el hidden domain
    - Después, asegurarme de lo de arriba pero para el learned domain (pensar qué pasa al ejecutar acciones a partir del all-true init state y también con _forward_progression_learned_domain)
        - Asegurarme de que llego al mismo learned_state usando _forward_progression_learned_domain() que usando el learned_domain a partir del all-true init state!!!
    - Por último, tengo que añadir los átomos que no aparecen en effectos como positivos -> PUEDE HABER ACCIONES QUE LOS TENGAN COMO PRECONDICIONES ASÍ QUE TIENEN QUE SER POSITIVOS!!!
"""

    # Para el learned state no será lo mismo (debido a los átomos ignorados)
    # Pero para el hidden state sí debería ser el mismo!! (el hidden domain debería funcionar bien!!)



"""

>>>>>>>>>>>>>> CREO QUE AQUELLOS ÁTOMOS QUE NO APARECEN EN EFECTOS LOS DEBO PONER A TRUE!!!
    - Si los quito del dominio, entonces aquellas acciones que los tienen en precondiciones no sería ejecutables!!!!
    - Pero esto es lo que hace que se apliquen acciones que no son ejecutables???


TODO
    - Comprobar para el hidden y learned domain que ejecutando acciones desde el dataset problem/all-true init state se llega al estado inicial del problema parseado
      (generated problem o translated problem, respectivamente)
        - VER SI LLEGO AL MISMO ESTADO USANDO LA FUNCIÓN _forward_progression_learned_domain



>>>>>>>>> TANTO PARA EL HIDDEN DOMAIN COMO EL LEARNED DOMAIN A VECES NO COINCIDE LA APLICABILIDAD DE TODA LA TRAZA (desde dataset problem o all-true init state)
          CON LA APP. DESDE EL INIT STATE (desde generated problem o translated problem)


>>>> learned_domain_predictions_partial siempre es all-zero ya que, desde el parsed problem_X_translated.pddl el plan es ejecutable!!!
    - El planner funciona!!!

>>>> learned_domain_predictions a veces contiene algún 1 (accion no aplicable) y otras veces no
    - Si contiene un 1 -> el learned domain predice correctamente que dicha traza no es aplicable (desde el all-true init state)

>>> Creo que learned_domain_predictions debe coincidir con hidden_domain_predictions --> Coincide la mayor parte de las veces!
    - Dada una traza que llega a un estado definido, la aplicabilidad de ambos dominios debería ser la misma
    


> CREO QUE LA APLICABILIDAD CON EL LEARNED DOMAIN DESDE 1) all-true init state y 2) desde el translated problem no son iguales!!!
    - ESTO PUEDE DECIR QUE NO SE GUARDAN BIEN LOS TRANSLATED PROBLEMS!!
    >>> learned_parser = parse_learned_domain_and_set_all_true(learned_domain_path) 
    - O QUIZÁS HAY ALGÚN PROBLEMA CON CÓMO OBTENGO EL ESTADO INICIAL USANDO _forward_progression_learned_domain
        (ESTE MÉTODO DEBERÍA OBTENER EL MISMO ESTADO QUE USANDO LIFTED PDDL A PARTIR DEL ALL-TRUE INIT STATE!!!)
        
        (quizás es un problema con los átomos que no aparecen en efectos etc.)






> Los resultados para todas las trazas to init son correctos -> ambos domains predicen que todas las acciones son ejecutables

CREO QUE PUEDE HABER ALGÚN PROBLEMA CON EL MAPPING DE ATOMS A ID USANDO EL USEFUL_LEARNED_ATOMS SOLO!!!



TRAS CAMBIAR SET POR LIST, AHORA EL STATE MAPPING ES SIEMPRE IGUAL!!!

AHORA EL DATASET DE INVALID TRACES Y LOS PROBLEMAS DE CADA TRAZA (translated y dataset problem) SON IGUALES!
    - Ahora los problemas también son iguales

- TODO:
    - Asegurarme de que el orden de hidden_atoms learned_atoms y hidden_domain_actions es el mismo tras cargar el state_map de disco
    - Asegurarme de que el plan que devuelve el planner es correcto -> debería ser ejecutable según el learned_parser!


Quitar sys.exit()
Quitar remove in _save_state_mapping_to_disk
"""



# > CREO QUE HAY MISMATCH ENTRE LA TRAZA COMPLETA DESDE EL DATASET PROBLEM Y LA TRAZA PARCIAL (PLAN) DESDE EL GENERATED/TRANSLATED PROBLEM!!


# The transformer and learned_domain (with all-true init state) are equivalent!!! -> Translation from transformer to learned_domain works!! -> Correcto
# Puedo dividir traces[0] en 1) traza para obtener init_state (está en el mapping dataset) y 2) parte del plan de problem_45_translate.pddl.soln -> Correcto



# Part of traces[0] that is in mapping dataset
# [load(8_10_2), load(7_9_3), unload(7_9_3), fly(8_2_3), load(8_9_3), drive(7_3_5_1), drive(7_5_3_1), unload(8_10_3), load(7_10_3), drive(7_3_5_1), drive(6_4_2_0), unload(7_10_5), fly(8_3_2), drive(7_5_3_1), drive(7_3_5_1), unload(8_9_2), fly(8_2_3), load(7_10_5), load(6_9_2), unload(7_10_5)
# It is an invalid trace, but does not include the last action so all these actions should be applicable nonetheless!!!

# For this part of traces[0] (the one used to obtain the generated problem init state) both the hidden domain and transformer predict all the actions are applicable!!

# Conclusion: subplan used to obtain gen. problem init state is applicable according to 1) the mapping dataset, 2) hidden domain (starting from trace init state/dataset problem), 3) transformer


# CREO QUE LO QUE PASA ES QUE EL PLANNER FUNCIONA MAL -> No exactamente porque entonces se debería cortar el plan antes (sub_plan = plan[:i+1])
# >>> PROBAR A COMPARAR APLICABILIDAD HIDDEN DOMAIN DESDE DATASET PROBLEM (TRACE INIT STATE) Y DESDE GENERATED PROBLEM CON SUBPLAN
#       -- DEBERÍAN COINCIDIR!!!!

# SI ES ASÍ, VER APPLICABILITY LEARNED DOMAIN FROM ALL-INIT STATE Y DEBERÍA COINCIDIR EXACTAMENTE CON LO QUE PREDICE EL TRANSFORMER!!!






# ----------- OLD

# NOTA -> PARECE QUE LA PRIMERA PORCIÓN DEL PLAN (PRIMERAS 6 ACCIONES ESTÁ BIEN) -> PERTENECEN AL DATASET Y EL HIDDEN DOMAIN LAS CLASIFICA COMO CORRECT ACTIONS
# El problema es la primera acción del plan, que es inválida -> (load ap0 p0 a0) / load(8_9_2)
# No obstante, si es inválida:
#       - Por qué se obtuvo con el learned domain? -> creo que porque el transformer predice mal la traza (aún tengo que comprobar applicability con learned domain)
#       - PERO SI EL HIDDEN DOMAIN PREDICE QUE NO ES APLICABLE POR QUÉ EN VALIDATE_PLANS (translate_and_plan.py) NO SE CORTA EL PLAN ANTES?
#           - VER LÍNEA 853 en translate_and_plan.py ---> Debido al "break" se tendría que haber salido antes!!
#               sub_plan = plan[:i+1] -> la última acción del plan debería ser la primera acción inválida, no debería seguir ejecutando!!!


# QUIZÁS PUEDO VOLVER A EJECUTAR translate_and_plan.py con el mismo dataset e imprimir todo lo que pasa cuando se procesa la traza
# 'drive(7_3_5_1)', 'drive(6_2_4_0)', 'fly(8_3_2)', 'drive(7_5_3_1)', 'fly(8_2_3)', 'fly(8_3_2)' del training dataset
# (esta es la que da lugar al estado inicial del problema)
#          - VER SI LA APLICABILIDAD, OBJETOS, ETC. Y TODO ESTÁ CORRECTO!!


# VER FICHERO EN SUBLIME TEXT


# MAL -> NECESITO PARSER LOS PROBLEMAS DEL DATASET, NO LOS PROBLEMAS GENERADOS!!!

# Al guardar los planes inválidos, la clave del diccionario debería contener también el problema asociado con el estado inicial del problema!


# Debería suceder lo siguiente una vez parseemos bien los problemas (el problema del init state y no el generado)
#   - Hidden domain -> predice todo aplicable hasta la última acción (que es cuando hacemos sub_plan = plan[:i+1])
#   - Learned domain -> aplicable toda la traza
#   - Transformer -> aplicable toda la traza (ya que es igual al learned domain) -> YA HEMOS VISTO QUE NO PREDICE ESO!!!


# Y en cualquier caso tengo que ver por que el transformer se equivoca con la aplicabilidad de las trazas cuando en test obtiene tan
# buen accuracy!!!