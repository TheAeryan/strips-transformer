

(define (problem BW-rand-5)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5  - block)

(:init
(handempty)
(on b1 b2)
(on b2 b5)
(on b3 b1)
(ontable b4)
(on b5 b4)
(clear b3)
)

(:goal
(and
(on b3 b5)
(on b5 b4))
)
)


